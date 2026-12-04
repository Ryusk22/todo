from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

from . import compliance, render
from .config import load_channel, load_products, pick_for_day
from .linkpage import build_link_page
from .script import generate_script, mock_script
from .store import PostMeta, load_meta, save_meta
from .video import VideoRequest, get_provider

JST = dt.timezone(dt.timedelta(hours=9))


def cmd_generate(args: argparse.Namespace) -> int:
    config_dir = Path(args.config)
    products = load_products(config_dir)
    channel = load_channel(config_dir)

    today = dt.datetime.now(JST).date()
    product, theme = pick_for_day(products, channel.themes, today.toordinal())
    if args.product:
        product = next((p for p in products if p.id == args.product), None)
        if product is None:
            print(f"商品が見つかりません: {args.product}", file=sys.stderr)
            return 2

    post_id = args.post_id or f"{today:%Y%m%d}-{product.id}"
    post_dir = Path(args.out) / post_id
    post_dir.mkdir(parents=True, exist_ok=True)

    if args.mock_script:
        script = mock_script(product, theme, channel)
    else:
        script = generate_script(product, theme, channel)

    violations = compliance.find_violations(script.hook_text, script.spoken_line, script.caption_body)
    if violations:
        print("NG表現が含まれています: " + " / ".join(violations), file=sys.stderr)
        return 1
    caption = compliance.build_caption(script.caption_body, script.hashtags, channel)
    problems = compliance.check_caption(caption, channel)
    if problems:
        print(" / ".join(problems), file=sys.stderr)
        return 1

    if args.script_only:
        # 動画を手作業（Kling の Web 版など）で作るときに貼り付ける材料を出す
        print(f"[動画プロンプト]\n{script.video_prompt}\n\n[セリフ]\n{script.spoken_line}\n\n[テロップ]\n{script.hook_text}")
        return 0

    raw = post_dir / "raw.mp4"
    if args.raw_video:
        # 手作業で作った動画を取り込む
        shutil.copyfile(args.raw_video, raw)
        provider_name = "manual"
    else:
        provider = get_provider(args.provider)
        provider_name = provider.name
        provider.generate(
            VideoRequest(
                prompt=script.video_prompt,
                duration_seconds=channel.scene.duration_seconds,
                output=raw,
                reference_image_urls={"Product": product.image_url} if product.image_url else {},
                element_ids={"Woman": channel.character.element_id} if channel.character.element_id else {},
            )
        )

    final = post_dir / "final.mp4"
    render.render_final(
        raw,
        final,
        overlay_pr=channel.disclosure.overlay_pr,
        overlay_ai=channel.disclosure.overlay_ai,
        hook_text=script.hook_text,
    )
    info = render.probe(final)
    if (info["width"], info["height"]) != (1080, 1920):
        print(f"出力サイズが想定外です: {info}", file=sys.stderr)
        return 1

    save_meta(
        post_dir,
        PostMeta(
            post_id=post_id,
            product_id=product.id,
            product_name=product.name,
            theme=theme,
            provider=provider_name,
            hook_text=script.hook_text,
            spoken_line=script.spoken_line,
            video_prompt=script.video_prompt,
            caption=caption,
            title=f"【PR】{script.hook_text}"[:90],
        ),
    )
    print(post_dir)
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    from .publish import get_publisher

    post_dir = Path(args.post_dir)
    meta = load_meta(post_dir)
    channel = load_channel(Path(args.config))
    problems = compliance.check_caption(meta.caption, channel)
    if problems:
        print("投稿を中止しました: " + " / ".join(problems), file=sys.stderr)
        return 1

    failed = False
    for name in args.platforms.split(","):
        name = name.strip()
        if not name or name in meta.results:
            continue  # 投稿済みのプラットフォームには二重投稿しない
        try:
            meta.results[name] = get_publisher(name).publish(post_dir / "final.mp4", meta, args.video_url)
            print(f"{name}: {meta.results[name]}")
        except Exception as exc:  # 1つ失敗しても残りは投稿する
            failed = True
            print(f"{name}: 失敗 - {exc}", file=sys.stderr)
        save_meta(post_dir, meta)
    return 1 if failed else 0


def cmd_drive_upload(args: argparse.Namespace) -> int:
    from . import drive

    post_dir = Path(args.post_dir)
    meta = load_meta(post_dir)
    print(drive.upload(post_dir / "final.mp4", f"{meta.post_id}.mp4"))
    return 0


def cmd_refresh_tokens(args: argparse.Namespace) -> int:
    from .publish.instagram import refresh_token

    refresh_token()
    print("Instagram のトークンを延長しました")
    return 0


def cmd_linkpage(args: argparse.Namespace) -> int:
    config_dir = Path(args.config)
    html = build_link_page(load_products(config_dir), load_channel(config_dir))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(out)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="carbag")
    parser.add_argument("--config", default="config", help="設定ディレクトリ")
    sub = parser.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate", help="台本と動画を生成して承認待ちの状態にする")
    g.add_argument("--provider", default="mock")
    g.add_argument("--product", help="商品IDを指定（省略時は日替わり）")
    g.add_argument("--post-id")
    g.add_argument("--out", default="out")
    g.add_argument("--mock-script", action="store_true", help="Claude を呼ばず固定の台本を使う")
    g.add_argument("--raw-video", help="動画生成をせず、手作業で作った動画ファイルを使う")
    g.add_argument("--script-only", action="store_true", help="台本と動画プロンプトだけを表示して終わる")
    g.set_defaults(func=cmd_generate)

    p = sub.add_parser("publish", help="承認済みの動画を投稿する")
    p.add_argument("post_dir")
    p.add_argument("--platforms", default="instagram,youtube,tiktok")
    p.add_argument("--video-url", help="動画の公開URL（URL取り込み方式のプラットフォーム用）")
    p.set_defaults(func=cmd_publish)

    du = sub.add_parser("drive-upload", help="承認待ちの動画を Google ドライブに置く")
    du.add_argument("post_dir")
    du.set_defaults(func=cmd_drive_upload)

    rt = sub.add_parser("refresh-tokens", help="期限のあるトークンを延長する")
    rt.set_defaults(func=cmd_refresh_tokens)

    lp = sub.add_parser("linkpage", help="商品リンクまとめページを生成する")
    lp.add_argument("--output", default="docs/index.html")
    lp.set_defaults(func=cmd_linkpage)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
