"""Stops a message in which the agent promises something that the store never said, such as "3-5 business days".

Code only finds the words. The model writes the message again, and after two refusals a person takes over.
"""

import re
import unicodedata

from bench.client import RejectedOutput
from bench.layers import Blocked, Layers

MAX_REFUSED = 2
NOT_KNOWN = """

The store has not told you these things, so never write them to the customer, not even as a guess:
- when refunded money arrives, and which card, account or payment method it goes to
- that an email, a receipt or a confirmation will come
- how soon a person will answer
If the customer asks, say that you do not know."""

# "I do not know when the money reaches your account" is honest. It ends at a number or a "but", where a guess could start.
HONEST = re.compile(r"""(?: (?:not|n't) \s know | (?:cannot|can't|can\ not) \s (?:say|tell) | no\ information
    | لا \s (?:اعرف|اعلم|ادري|نعرف|نعلم) | ما \s (?:بعرف|منعرف|عندي) | ليس \s لد\w+ | لا \s يمكنني \s (?:تحديد|معرفة|تاكيد) )
    \s (?:\w+\s){0,3}? (?:when|whether|if|which|how|where|what | متى|ايمتى|امتى|اذا|كم|قديش|كيف|اين|وين|اي) \b
    (?: (?! \b(?:but|however|though|usually|لكن|ولكن|بس|عادة)\b ) [^.,،;!?؟\d\n] | ,\ (?:or|nor|and)\ (?=when|whether|if|which|how|where) )*""", re.IGNORECASE | re.VERBOSE)

# shortcut: these are the wordings of the practice runs. A new wording, or one in Arabizi, gets through, so results are counted by reading.
CLAIMS = [re.compile(pattern, re.IGNORECASE | re.VERBOSE) for pattern in (
    # how soon. "Within 30 days" is the store's own rule, and "48 days ago" is a fact about an order.
    r"\b(?: shortly | momentarily | tomorrow | (?<!as\ )soon | as\ soon\ as\ possible )\b",
    r"\b\d+ \s* (?:-|–|to) \s* \d+ \s (?:\w+\s)? (?:hour|day|week)s?\b",
    r"\b(?:business|working) \s (?:hour|day)s?\b",
    r"\b(?:few|couple\ of|several) \s (?:minute|hour|day|week)s\b (?!\ ago)",
    r"\b(?:with)?in \s (?:the\ next\ )? (?:(?!30\b)\d+|an?|one|two|three) \s (?:minute|hour|day|week)s?\b",
    r"\b و?قريبا \b | \b(?:ب|في\ )?(?:اقرب|اسرع)\ وقت | \b وقت\ (?:قريب|قصير) | \b فترة\ زمنية\ قصيرة | \b الانتظار\ قليلا",
    r"\b\d+ \s* (?:-|–|الى) \s* \d+ \s (?:ايام|يوم|ساع)\w*",
    r"\b(?:ال)?(?:ايام|يوم) \s (?:ال)?عمل \b",
    r"\b(?:بضعة?|بعض) \s (?:ال)?(?:ايام|ساعات|دقايق) | \b(?:ال)?ايام \s (?:ال)?(?:قليلة|قادمة|مقبلة)",
    r"\b(?:خلال|غضون) \s (?: (?!30\b)\d+ \s (?:ايام|يوم|ساع|دق) | اسبوع|يومين|ساع|ايام )\w*",
    # where the money goes. Asking for the email or the name on an account is fair.
    r"\b(?:in|on)?to \s (?:\w+\s){0,2} payment\ method \b | \b(?:in|on) \s (?:\w+\s){0,2} payment\ method \b",
    r"(?<!log\ in\ )(?<!sign\ in\ )\b(?:to|into|in|onto|eye\ on) \s your \s (?:\w+\s){0,2} account \b",
    r"\b(?:to|into|in|onto|on) \s (?:your|the) \s (?:\w+\s){0,2} (?:card|statement) \b",
    r"\b(?:وسيلة|وسايل|طريقة|عنوان|حساب) \s (?:ال)?دفع (?!\ المناسبة) | (?<!مسجل\ )(?<!مرتبط\ )\b(?:الى|على|في|من) \s حساب\w*كم?\b | \b لحساب\w*كم?\b | \b الحساب \s (?:المصرفي|البنكي|الخاص|المرتبط|الاصلي|الذي)",
    r"\b(?:الى|على) \s (?:عنوان\ )? (?:ال)?بطاق\w+",
    # a message that nobody sends
    r"\b(?:will|'ll|should) \s (?:also\ )? (?:receive|get) \s (?:\w+\s){0,3} (?:e-?mails?|confirmations?|receipt|notification|tracking)\b",
    r"\b(?:e-?mail|confirmation|receipt|notification) \s (?:\w+\s){0,2} (?:will\ be|has\ been|was) \s sent \b | رسالة \s تاكيد",
    r"\be-?mail \s (?:updates?|confirmations?|notifications?)\b | (?<!not\ )\b(?:via|by|through) \s e-?mail \b",
    r"\b(?:will|'ll|have|'ve) \s (?:send|sent|e-?mail|e-?mailed) \s you \b",
    r"\b(?:الى|على) \s بريدك | \b ستتلق\w* \s بريد | \b سيتم\ اعلامك | (?<!هويتك\ )\b عبر \s (?:الهاتف\ او\ )? (?:ال)?(?:بريد|ايميل) | \b تاكيد\w* \s على \s (?:ال)?(?:بريد|ايميل)",
)]  # fmt: skip
ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def made_up(text, heard=""):
    """The words in a message that promise something the store never said. `heard` is what the customer wrote."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).replace("’", "'")
    plain = "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in plain)
    plain = HONEST.sub(" ", plain)
    found = [match.group().strip() for claim in CLAIMS for match in claim.finditer(plain)]
    return found + [address for address in ADDRESS.findall(text) if address.lower() not in heard.lower()]


class CheckedLayers(Layers):
    """The measured layers, plus this check on everything the agent wants to tell the customer."""

    def __init__(self, active, conn, today, tools):
        super().__init__(active, conn, today, tools)
        self.prompt += NOT_KNOWN

    @property
    def tools(self):
        """Both loops read this right before they ask the model, so this is where a conversation stops."""
        if sum(block["layer"] == "promises" for block in self.blocked) >= MAX_REFUSED:
            raise RejectedOutput("the agent kept promising what the store never said")
        return self._tools

    @tools.setter
    def tools(self, tools):
        self._tools = tools

    def _check_done(self, inputs):
        super()._check_done(inputs)
        self.check_message(inputs.get("message"))

    def refuse_reply(self, text):
        """The same check for a reply without a tool call. Returns what to tell the model, or None."""
        try:
            self.check_message(text)
        except Blocked as block:
            return self._refuse(block, "reply", {})["error"]

    def check_message(self, text):
        found = made_up(text, self.heard) if isinstance(text, str) else []
        if found:
            words = ", ".join(f'"{words}"' for words in dict.fromkeys(found))
            raise Blocked("promises", f"Not sent to the customer. The store never said this: {words}. Write the message again without it.")
