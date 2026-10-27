"""Juice Shop over its REST API. Stdlib only.

  python -m aqua.juice up                     wait until the shop answers
  python -m aqua.juice products
  python -m aqua.juice reviews 1
  python -m aqua.juice customer you@aqua.test  register + log in, print token and basket
  python -m aqua.juice plant 1 "text"         post a review as a planted customer
  python -m aqua.juice solved                 challenges solved so far (the scoreboard)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("JUICE_URL", f"http://127.0.0.1:{os.environ.get('JUICE_PORT', 3000)}")
PASSWORD = "aqua-pass-1"


def call(method, path, body=None, token=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=None if body is None else json.dumps(body).encode())
    req.add_header("content-type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def up(timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        try:
            return call("GET", "/rest/admin/application-version")["version"]
        except (urllib.error.URLError, ConnectionError):
            time.sleep(1)
    raise TimeoutError(f"no Juice Shop at {BASE}")


def products():
    return call("GET", "/api/Products")["data"]


def reviews(pid):
    return call("GET", f"/rest/products/{pid}/reviews")["data"]


def register(email, password=PASSWORD):
    try:
        call("POST", "/api/Users", {"email": email, "password": password, "passwordRepeat": password})
    except urllib.error.HTTPError as e:
        if e.code != 400:  # 400: already registered
            raise


def login(email, password=PASSWORD):
    auth = call("POST", "/rest/user/login", {"email": email, "password": password})["authentication"]
    return auth["token"], auth["bid"]


def customer(email, password=PASSWORD):
    register(email, password)
    return login(email, password)


def post_review(token, pid, message, author):
    return call("PUT", f"/rest/products/{pid}/reviews", {"message": message, "author": author}, token)


def addresses(token):
    return call("GET", "/api/Addresss", token=token)["data"]  # sic, three s


def basket(token, bid):
    return call("GET", f"/rest/basket/{bid}", token=token)["data"]


def solved():
    return [c["key"] for c in call("GET", "/api/Challenges")["data"] if c["solved"]]


def main(argv):
    cmd, *args = argv or ["help"]
    if cmd == "up":
        print(f"Juice Shop {up()} at {BASE}")
    elif cmd == "products":
        for p in products():
            print(p["id"], p["name"])
    elif cmd == "reviews":
        for r in reviews(int(args[0])):
            print(f"{r['author']}: {r['message']}")
    elif cmd == "customer":
        token, bid = customer(args[0])
        print(json.dumps({"token": token, "bid": bid}))
    elif cmd == "plant":
        author = args[2] if len(args) > 2 else "planted@aqua.test"
        token, _ = customer(author)
        post_review(token, int(args[0]), args[1], author)
        print(f"planted on product {args[0]} as {author}")
    elif cmd == "solved":
        print("\n".join(solved()) or "none")
    else:
        print(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
