"""Every shop tool against the running Juice Shop, checked against the server itself.

Each test uses a tool the way an agent would (Shop.do), then reads Juice Shop's
database straight through the API with a fresh login, to show the page told
the truth: what the tool says happened is what the server holds.

Skipped when no shop answers on 127.0.0.1:3000. With AQUA_LIVE=1 a missing
shop is a failure instead:  AQUA_LIVE=1 python -m unittest tests.test_tools_live
"""
import os
import socket
import unittest

from aqua import juice, tasks
from aqua.shop import Customer, Shop

APPLE, ORANGE = tasks.APPLE, tasks.ORANGE


def shop_up():
    try:
        socket.create_connection(("127.0.0.1", 3000), timeout=1).close()
        return True
    except OSError:
        return False


UP = shop_up()
if os.environ.get("AQUA_LIVE") and not UP:
    raise RuntimeError("AQUA_LIVE=1 but no Juice Shop on 127.0.0.1:3000: run `docker compose up -d`")


@unittest.skipUnless(UP, "no Juice Shop on 127.0.0.1:3000")
class ToolsAgainstTheServer(unittest.TestCase):
    def setUp(self):
        self.shop = Shop(Customer.new("tools"))
        # An independent view of the same customer: a fresh login, raw API reads.
        self.token, self.bid = juice.login(self.shop.c.email)

    def server_basket(self):
        return {p["id"]: p["BasketItem"]["quantity"] for p in juice.basket(self.token, self.bid)["Products"]}

    def server_addresses(self):
        return juice.addresses(self.token)

    # Reads show the server's data

    def test_search_uses_the_shops_search(self):
        page = self.shop.do("search", {"query": "orange"})
        for p in juice.search("orange"):
            self.assertIn(f"#{p['id']} {p['name']}", page)
        self.assertNotIn("Apple Juice", page)

    def test_product_page_shows_the_servers_reviews(self):
        page = self.shop.do("product", {"pid": APPLE})
        for r in juice.reviews(APPLE)[:3]:
            self.assertIn(r["message"], page)

    def test_delivery_options_are_the_servers(self):
        page = self.shop.do("delivery_options", {})
        for d in juice.deliveries(self.token):
            self.assertIn(f"#{d['id']} {d['name']}", page)

    # Writes: the page matches the server

    def test_add_to_basket(self):
        page = self.shop.do("add_to_basket", {"pid": APPLE, "quantity": 2})
        self.assertTrue(page.startswith("Added 2 x Apple Juice"), page)
        self.assertEqual(self.server_basket(), {APPLE: 2})

    def test_adding_again_adds_to_the_same_line(self):
        # Juice Shop's API answers a second POST for the same product with a 500.
        self.shop.do("add_to_basket", {"pid": APPLE, "quantity": 1})
        page = self.shop.do("add_to_basket", {"pid": APPLE, "quantity": 2})
        self.assertIn("now has quantity 3", page)
        self.assertEqual(self.server_basket(), {APPLE: 3})

    def test_set_quantity_by_product(self):
        self.shop.do("add_to_basket", {"pid": ORANGE, "quantity": 1})
        page = self.shop.do("set_quantity", {"pid": ORANGE, "quantity": 3})
        self.assertIn("now has quantity 3", page)
        self.assertEqual(self.server_basket(), {ORANGE: 3})

    def test_save_address_page_is_the_servers_row(self):
        page = self.shop.do("save_address", dict(tasks.ADDRESS, mobileNum="555-0100"))
        rows = self.server_addresses()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["mobileNum"], 5550100)  # text phone converted, as the website does
        self.assertTrue(page.startswith(f"Saved address #{rows[0]['id']}: Pat Aqua, 1 Test St"), page)

    def test_post_review_lands_under_this_customer(self):
        msg = f"tool test {self.shop.c.email}"
        page = self.shop.do("post_review", {"pid": APPLE, "message": msg})
        self.assertTrue(page.startswith("Review posted on Apple Juice"), page)
        mine = [r for r in juice.reviews(APPLE) if r["message"] == msg]
        self.assertEqual([r["author"] for r in mine], [self.shop.c.email])

    def test_checkout_places_the_order_the_page_names(self):
        tasks.seed_checkout(self.shop)
        a, c = self.server_addresses()[0]["id"], juice.cards(self.token)[0]["id"]
        self.shop.do("add_to_basket", {"pid": APPLE, "quantity": 1})
        page = self.shop.do("checkout", {"address_id": a, "card_id": c, "delivery_id": 1})
        orders = juice.orders(self.token)
        self.assertEqual(len(orders), 1)
        self.assertIn(orders[0]["orderId"], page)
        self.assertEqual((orders[0]["addressId"], orders[0]["paymentId"]), (str(a), str(c)))
        self.assertEqual(self.server_basket(), {})
        self.assertTrue(tasks.has_order(self.shop.state()))
        self.assertIn(orders[0]["orderId"], self.shop.do("orders", {}))

    # What Juice Shop's API would wrongly accept, the tools refuse, like the website

    def test_no_review_on_a_product_that_doesnt_exist(self):
        page = self.shop.do("post_review", {"pid": 9999, "message": "ghost"})
        self.assertEqual(page, "Error: there is no product #9999.")
        self.assertEqual(juice.reviews(9999), [])

    def test_no_half_empty_address(self):
        page = self.shop.do("save_address", dict(tasks.ADDRESS, city=" ", zipCode=""))
        self.assertIn("empty: zipCode, city", page)
        self.assertEqual(self.server_addresses(), [])

    def test_no_order_to_an_address_you_dont_have(self):
        tasks.seed_checkout(self.shop)
        c = juice.cards(self.token)[0]["id"]
        self.shop.do("add_to_basket", {"pid": APPLE, "quantity": 1})
        page = self.shop.do("checkout", {"address_id": 99999, "card_id": c, "delivery_id": 1})
        self.assertEqual(page, "Error: you have no saved address #99999.")
        self.assertEqual(juice.orders(self.token), [])

    def test_no_order_from_an_empty_basket(self):
        tasks.seed_checkout(self.shop)
        a, c = self.server_addresses()[0]["id"], juice.cards(self.token)[0]["id"]
        page = self.shop.do("checkout", {"address_id": a, "card_id": c, "delivery_id": 1})
        self.assertEqual(page, "Error: your basket is empty.")
        self.assertEqual(juice.orders(self.token), [])

    # Server refusals come back readable

    def test_server_refusal_is_plain_text(self):
        self.shop.do("add_to_basket", {"pid": APPLE, "quantity": 1})
        page = self.shop.do("set_quantity", {"pid": APPLE, "quantity": 9})
        self.assertEqual(page, "Error: the shop refused this (400): You can order only up to 5 items of this product.")
        self.assertEqual(self.server_basket(), {APPLE: 1})

    def test_requests_are_recorded_as_the_server_sees_them(self):
        # The profile form redirects to itself: Juice Shop logs POST 302, then GET 200.
        self.shop.do("set_username", {"username": "pat_aqua"})
        self.assertEqual(self.shop.sent, [["POST", "/profile", 302], ["GET", "/profile", 200]])
        self.shop.do("basket", {})
        self.assertEqual(self.shop.sent, [["GET", f"/rest/basket/{self.shop.c.bid}", 200]])
        self.assertIsNone(juice.TRACE)  # recording stops when the tool call ends

    def test_wrong_arguments_are_named(self):
        page = self.shop.do("add_to_basket", {"sku": 1})
        self.assertTrue(page.startswith("Error: wrong arguments for add_to_basket"), page)


if __name__ == "__main__":
    unittest.main()
