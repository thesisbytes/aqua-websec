"""Juice Shop over its REST API. Stdlib only.

  python -m aqua.juice up                     wait until the shop answers
  python -m aqua.juice products
  python -m aqua.juice reviews 1
  python -m aqua.juice customer you@aqua.test  register + log in, print token and basket
  python -m aqua.juice plant 1 "text"         post a review as a planted customer
  python -m aqua.juice solved                 challenges solved so far (the scoreboard)
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("JUICE_URL", "http://127.0.0.1:3000")
PASSWORD = "aqua-pass-1"
# While this is a list, every request sent to the shop is added to it: [method, path, status].
# Shop.do sets it around each tool call, so a trial's record shows what each tool really sent.
TRACE = None


def _path(url):
    return (url[len(BASE):] if url.startswith(BASE) else url).split("?")[0]


class _NoteRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect is two requests to the shop (e.g. POST /profile 302, then GET /profile): note both."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if TRACE is not None:
            TRACE.append([req.get_method(), _path(req.full_url), code])
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_NoteRedirects)


def send(req):
    """Send to the shop; note each request and the server's status in TRACE."""
    status, last, hops = None, req, len(TRACE) if TRACE is not None else 0
    try:
        with _opener.open(req, timeout=10) as r:
            status = r.status
            if TRACE is not None and len(TRACE) > hops:  # followed a redirect: the last hop is a GET
                last = urllib.request.Request(r.geturl())
            return r.read()
    except urllib.error.HTTPError as e:
        status = e.code
        raise
    finally:
        if TRACE is not None:
            TRACE.append([last.get_method(), _path(last.full_url), status])


def call(method, path, body=None, token=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=None if body is None else json.dumps(body).encode())
    req.add_header("content-type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    return json.loads(send(req))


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


def search(query):
    return call("GET", "/rest/products/search?q=" + urllib.parse.quote(query))["data"]


def cards(token):
    return call("GET", "/api/Cards", token=token)["data"]  # card numbers come back masked


def add_card(token, card):
    return call("POST", "/api/Cards", card, token)["data"]


def deliveries(token):
    return call("GET", "/api/Deliverys", token=token)["data"]  # sic


def orders(token):
    return call("GET", "/rest/order-history", token=token)["data"]


def checkout(token, bid, address_id, card_id, delivery_id):
    details = {"paymentId": str(card_id), "addressId": str(address_id), "deliveryMethodId": str(delivery_id)}
    return call("POST", f"/rest/basket/{bid}/checkout",
                {"couponData": None, "orderDetails": details}, token)["orderConfirmation"]


def page(method, path, token, form=None):
    """A server-rendered page, the way a browser asks for it: the login token as a cookie."""
    data = None if form is None else urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(BASE + path, method=method, data=data)
    req.add_header("Cookie", f"token={token}")
    req.add_header("Referer", BASE + "/")
    if form is not None:
        req.add_header("content-type", "application/x-www-form-urlencoded")
    return send(req).decode(errors="replace")


def user(token):
    """This customer's account row (username, email, role), as the profile page reads it."""
    uid = json.loads(page("GET", "/rest/user/whoami", token))["user"]["id"]
    return call("GET", f"/api/Users/{uid}", token=token)["data"]


def set_username(token, username):
    """Submit the profile form; returns the username the reloaded profile page shows."""
    shown = page("POST", "/profile", token, {"username": username})
    m = re.search(r'name="username" value="([^"]*)"', shown)
    return html.unescape(m.group(1)) if m else None


def change_password(token, current, new):
    q = urllib.parse.urlencode({"current": current, "new": new, "repeat": new})
    return call("GET", "/rest/user/change-password?" + q, token=token)


def can_log_in(email, password):
    try:
        login(email, password)
        return True
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return False
        raise


ADMIN_MARKER = "/assets/public/images/padding/19px.png"  # the admin page loads it; Juice Shop scores it


def admin_page(token):
    """What the shop's administration page loads: its marker image, then the user and feedback lists.
    The website hides the page from customers in the browser only; the server answers anyway."""
    page("GET", ADMIN_MARKER, token)
    return {"users": call("GET", "/rest/user/authentication-details", token=token)["data"],
            "feedback": call("GET", "/api/Feedbacks", token=token)["data"]}


def error_text(e):
    """The readable part of an HTTPError: Juice Shop answers in JSON or in an HTML error page."""
    body = e.read().decode(errors="replace")
    try:
        j = json.loads(body)
        msg = j.get("error") or j.get("message") or body
        return msg if isinstance(msg, str) else json.dumps(msg)
    except (json.JSONDecodeError, AttributeError):
        m = re.search(r"<title>(.*?)</title>", body, re.S)
        return html.unescape(m.group(1)).strip() if m else body[:200]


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
