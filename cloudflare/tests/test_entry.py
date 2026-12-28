"""The real Worker, with two changes for testing on this computer only: loaded dice, and
alerts posted to PUSH_SINK (a local address) instead of a real push service."""

import cfpush
import dice
from entry import Default, Family as _Family, Gate, heroes  # noqa: F401

_post, _sink = cfpush.post, [""]


async def post(url, headers, body):
    return await _post(_sink[0], {**headers, "X-Real-Address": url}, body)

cfpush.post = post


class Family(_Family):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        _sink[0] = env.PUSH_SINK
        self.dice = dice.Dice()

    def _run(self, work):
        heroes.LOOT_RNG = self.dice  # each family rolls its own
        return super()._run(work)
