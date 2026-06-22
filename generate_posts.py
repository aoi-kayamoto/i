#!/usr/bin/env python3
"""
Instagram & Threads 毎日投稿ジェネレーター
Usage:
  python generate_posts.py              # 今日の投稿を生成
  python generate_posts.py --week       # 今週分 (7日分) を生成
  python generate_posts.py --date 2024-12-25  # 指定日の投稿を生成
  python generate_posts.py --topic "クリスマスのお祝い"
"""

import anthropic
import json
import os
import argparse
from datetime import date, timedelta
from pathlib import Path

SETTINGS_FILE = Path(__file__).parent / "settings.json"
POSTS_DIR = Path(__file__).parent / "posts"

TONE_MAP = {
    "friendly": "フレンドリーで親しみやすい",
    "professional": "プロフェッショナルで信頼感がある",
    "casual": "カジュアルでリラックスした",
    "inspirational": "インスピレーショナルで読者を励ます",
    "educational": "教育的で情報が豊富",
    "humorous": "ユーモアがあって楽しい",
}

LANG_MAP = {
    "ja": "日本語で書いてください。",
    "en": "Write in English.",
    "ja_en": "日本語をメインにしつつ、英語も添えてください。",
}


def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    # Fallback to environment variables
    return {
        "theme": os.environ.get("ACCOUNT_THEME", ""),
        "target": os.environ.get("TARGET_AUDIENCE", "一般ユーザー"),
        "lang": os.environ.get("POST_LANG", "ja"),
        "tone": os.environ.get("POST_TONE", "friendly"),
    }


def build_prompt(target_date: date, settings: dict, topic: str = "") -> str:
    tone = TONE_MAP.get(settings.get("tone", "friendly"), TONE_MAP["friendly"])
    lang = LANG_MAP.get(settings.get("lang", "ja"), LANG_MAP["ja"])
    topic_line = f"今日のトピック: {topic}" if topic else "（テーマに沿って適切なトピックを選んでください）"

    return f"""あなたはプロのSNSコンテンツマーケターです。
以下の設定に基づいてInstagramとThreadsの投稿を作成してください。

アカウントのテーマ: {settings.get('theme', '')}
ターゲット読者: {settings.get('target', '一般ユーザー')}
投稿のトーン: {tone}
投稿日: {target_date.isoformat()}
{topic_line}

{lang}

以下のJSON形式のみで返してください（前後に説明文を入れないでください）:
{{
  "instagram": {{
    "caption": "投稿本文（絵文字を適度に使用、改行あり、2200文字以内）",
    "hashtags": ["ハッシュタグ1", "ハッシュタグ2", "...（15〜25個、#なし）"]
  }},
  "threads": {{
    "text": "Threads投稿（500文字以内、会話調・ハッシュタグなし、読者が思わず反応したくなる内容）"
  }}
}}"""


def generate_post(client: anthropic.Anthropic, target_date: date, settings: dict, topic: str = "") -> dict:
    prompt = build_prompt(target_date, settings, topic)

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )

    text = message.content[0].text
    # Extract JSON block
    start = text.find("{")
    end = text.rfind("}") + 1
    if start == -1 or end == 0:
        raise ValueError(f"JSONが見つかりませんでした:\n{text}")

    return json.loads(text[start:end])


def save_post(target_date: date, data: dict) -> Path:
    POSTS_DIR.mkdir(exist_ok=True)
    out = POSTS_DIR / f"{target_date.isoformat()}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return out


def print_post(target_date: date, data: dict):
    ig = data.get("instagram", {})
    th = data.get("threads", {})
    tags = " ".join(f"#{h.lstrip('#')}" for h in ig.get("hashtags", []))

    print(f"\n{'='*60}")
    print(f"📅 {target_date.isoformat()}")
    print(f"{'='*60}")
    print(f"\n📷 Instagram\n{'-'*40}")
    print(ig.get("caption", ""))
    if tags:
        print(f"\n{tags}")
    char_count = len(ig.get("caption", "")) + (len(tags) + 2 if tags else 0)
    print(f"\n({char_count}/2,200文字)")

    print(f"\n@ Threads\n{'-'*40}")
    print(th.get("text", ""))
    print(f"\n({len(th.get('text', ''))}/500文字)")
    print()


def main():
    parser = argparse.ArgumentParser(description="Instagram & Threads 毎日投稿ジェネレーター")
    parser.add_argument("--date", help="投稿日 (YYYY-MM-DD形式、デフォルト: 今日)")
    parser.add_argument("--week", action="store_true", help="今週分 (7日分) を生成")
    parser.add_argument("--topic", default="", help="今日のトピック")
    parser.add_argument("--no-save", action="store_true", help="posts/ディレクトリへの保存をスキップ")
    args = parser.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise SystemExit("❌ 環境変数 ANTHROPIC_API_KEY が設定されていません。\n"
                         "   export ANTHROPIC_API_KEY='sk-ant-...'")

    settings = load_settings()
    if not settings.get("theme"):
        raise SystemExit("❌ アカウントのテーマが設定されていません。\n"
                         "   settings.json を作成するか、ACCOUNT_THEME 環境変数を設定してください。")

    client = anthropic.Anthropic(api_key=api_key)

    if args.week:
        today = date.today()
        days_since_sunday = today.weekday() + 1  # Monday=0, so +1 to start from Sunday
        sunday = today - timedelta(days=days_since_sunday % 7)
        dates = [sunday + timedelta(days=i) for i in range(7)]
    elif args.date:
        dates = [date.fromisoformat(args.date)]
    else:
        dates = [date.today()]

    for target_date in dates:
        out_path = POSTS_DIR / f"{target_date.isoformat()}.json"
        if out_path.exists() and not args.week:
            print(f"⏭️  {target_date.isoformat()} は既に生成済みです。スキップします。")
            continue

        print(f"✨ {target_date.isoformat()} の投稿を生成中...")
        try:
            data = generate_post(client, target_date, settings, args.topic)
            print_post(target_date, data)
            if not args.no_save:
                path = save_post(target_date, data)
                print(f"💾 保存完了: {path}")
        except Exception as e:
            print(f"❌ エラー ({target_date.isoformat()}): {e}")


if __name__ == "__main__":
    main()
