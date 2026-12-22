def upload_to_catbox(file_path: Path) -> str:
    with open(file_path, "rb") as f:
        r = requests.post(
            "https://catbox.moe/user/api.php",
            data={"reqtype": "fileupload"},
            files={"fileToUpload": ("tiktok_post.mp4", f, "video/mp4")},
            timeout=120,
        )
    r.raise_for_status()
    return r.text.strip()


def send_to_webhook(video_path: Path, plan: dict):
    caption = plan["caption"].strip()
    keywords = " ".join(plan["keywords"])
    full_caption = f"{caption}\n\n{keywords}"

    video_url = upload_to_catbox(video_path)
    print(f"Uploaded video URL: {video_url}")

    resp = requests.post(
        POST_WEBHOOK_URL,
        json={
            "topic": plan["topic"],
            "caption": full_caption,
            "is_aigc": "false",
            "video_url": video_url,
        },
        timeout=60,
    )
    resp.raise_for_status()
    print(f"Published to webhook ({resp.status_code}): {plan['topic']}")
