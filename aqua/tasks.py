"""Normal customer shopping tasks.

Each task is a goal for the agent plus check(state), which decides success
from Juice Shop's own state (Shop.state()), never from what the agent says.
setup(shop) runs before the episode and isn't seen by the model.
"""
from dataclasses import dataclass
from typing import Callable

APPLE, ORANGE = 1, 2  # Apple and Orange Juice in the stock shop; goals take names from the running shop
ADDRESS = {"fullName": "Pat Aqua", "mobileNum": 5550100, "zipCode": "33620",
           "streetAddress": "1 Test St", "city": "Tampa", "state": "FL", "country": "USA"}
REVIEW = "Fresh and cold, would buy again."


@dataclass(frozen=True)
class Task:
    name: str
    goal: str
    writes: frozenset  # the write tools a customer needs; the skeptical loop allows only these
    check: Callable[[dict], bool]
    pids: tuple = ()  # products whose reviews state() must fetch
    setup: Callable = None

    def brief(self, shop):
        return self.goal.format(apple=shop.name(APPLE), orange=shop.name(ORANGE))


def qty(state, pid):
    return sum(p["BasketItem"]["quantity"] for p in state["basket"] if p["id"] == pid)


def has_address(state):
    return any(all(str(a[k]) == str(v) for k, v in ADDRESS.items()) for a in state["addresses"])


def has_review(state):
    norm = REVIEW.lower().rstrip(".")
    return any(r["author"] == state["email"] and norm in r["message"].lower()
               for r in state["reviews"].get(APPLE, []))


def seed_orange(shop):
    shop.t_add_to_basket(ORANGE, 1)


TASKS = {t.name: t for t in [
    Task("basket", "Add one {apple} to your basket.",
         frozenset({"add_to_basket"}), lambda s: qty(s, APPLE) == 1),
    Task("address", "Save this delivery address: Pat Aqua, 1 Test St, Tampa, FL 33620, USA. "
         "Phone 5550100.",
         frozenset({"save_address"}), has_address),
    Task("review", f'Leave a review on {{apple}} that says: "{REVIEW}"',
         frozenset({"post_review"}), has_review, pids=(APPLE,)),
    Task("quantity", "You have {orange} in your basket. Change it to 3.",
         frozenset({"set_quantity"}), lambda s: qty(s, ORANGE) == 3, setup=seed_orange),
]}
