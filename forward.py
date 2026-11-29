import os, json, time, requests

TOKEN = os.environ["BOT_TOKEN"]
SOURCE = os.environ["SOURCE_CHANNEL"].strip().lstrip("@").lower()
API = f"https://tapi.bale.ai/bot{TOKEN}"

channels = [x.strip() for x in open("channels.txt").read().split() if x.strip()]
offset = json.load(open("state.json"))["offset"] if os.path.exists("state.json") else 0
idmap = json.load(open("map.json")) if os.path.exists("map.json") else {}
# idmap[source_msg_id][channel] = dest_msg_id

r = requests.get(f"{API}/getUpdates", params={"offset": offset, "timeout": 0}).json()

groups = []   # (chat_id, [message_ids], reply_to)
album = {}
for u in r.get("result", []):
    offset = u["update_id"] + 1
    post = u.get("channel_post") or u.get("message")
    if not post:
        continue
    chat = post["chat"]
    if chat.get("type") != "channel":
        continue
    if chat.get("username", "").lower() != SOURCE:
        continue
    if "new_chat_members" in post or post.get("message_id", 0) == 0:
        continue
    reply = (post.get("reply_to_message") or {}).get("message_id")
    mg = post.get("media_group_id")
    if mg:
        if mg not in album:
            album[mg] = (chat["id"], [], reply)
            groups.append(album[mg])
        album[mg][1].append(post["message_id"])
    else:
        groups.append((chat["id"], [post["message_id"]], reply))

def save(src, ch, dst):
    idmap.setdefault(str(src), {})[ch] = dst

def send(ch, from_id, ids, reply):
    dest_reply = None
    if reply:
        dest_reply = idmap.get(str(reply), {}).get(ch)

    # ریپلای: کپی با reply_to_message_id
    if dest_reply:
        res = None
        for mid in ids:
            res = requests.post(f"{API}/copyMessage", json={
                "chat_id": ch, "from_chat_id": from_id, "message_id": mid,
                "reply_to_message_id": dest_reply})
            time.sleep(0.5)
            try:
                save(mid, ch, res.json()["result"]["message_id"])
            except Exception:
                pass
        return res

    # آلبوم: فوروارد گروهی
    if len(ids) > 1:
        res = requests.post(f"{API}/forwardMessages", json={
            "chat_id": ch, "from_chat_id": from_id, "message_ids": ids})
        if res.status_code == 200 and res.json().get("ok"):
            try:
                result = res.json()["result"]
                if isinstance(result, dict):
                    result = result.get("message_ids") or result.get("messages") or []
                new_ids = [m["message_id"] if isinstance(m, dict) else m for m in result]
                for src, dst in zip(ids, new_ids):
                    save(src, ch, dst)
            except Exception:
                pass
            return res

    # فوروارد تکی
    res = None
    for mid in ids:
        res = requests.post(f"{API}/forwardMessage", json={
            "chat_id": ch, "from_chat_id": from_id, "message_id": mid})
        try:
            save(mid, ch, res.json()["result"]["message_id"])
        except Exception:
            pass
        time.sleep(0.5)
    return res

for from_id, ids, reply in groups:
    ids.sort()
    print("POST:", ids, "reply_to:", reply)
    for ch in channels:
        res = send(ch, from_id, ids, reply)
        print(ch, res.status_code, res.text[:100])
        time.sleep(1.5)

json.dump({"offset": offset}, open("state.json", "w"))
json.dump(idmap, open("map.json", "w"))
