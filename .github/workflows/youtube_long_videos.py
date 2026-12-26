name: YouTube Long Videos (1:30)

on:
  workflow_dispatch:

permissions:
  contents: write

jobs:
  build_and_send:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repo
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install FFmpeg
        run: sudo apt-get update && sudo apt-get install -y ffmpeg

      - name: Install Python packages
        run: pip install google-genai requests pillow

      - name: Run 1:30 YouTube video generator
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          POST_WEBHOOK_URL: ${{ secrets.POST_WEBHOOK_URL }}
          YT_WEBHOOK_URL: ${{ secrets.YT_WEBHOOK_URL }}
          GH_TOKEN: ${{ github.token }}
        run: python youtube_long_videos.py

      - name: Save history so topics don't repeat
        run: |
          if [ -f yt_long_history.json ]; then
            git config user.name "github-actions[bot]"
            git config user.email "github-actions[bot]@users.noreply.github.com"
            git add yt_long_history.json
            git diff --cached --quiet || git commit -m "chore: update yt_long_history.json"
            git push
          fi
