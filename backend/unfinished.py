"""TRIAL, not switched on: does a transcript stop in the middle of a sentence? Judged by its last word alone."""

from __future__ import annotations

import os
import re
import unicodedata

HOLD = float(os.environ.get("KV_TRIAL_HOLD") or 0)     # seconds a request waits for the rest of the sentence; 0 is today's behaviour
LISTEN = float(os.environ.get("KV_TRIAL_LISTEN") or 0)     # seconds the voice keeps quiet when it notices itself that the owner stopped in the middle
WAIT_TOOL = {"name": "wait_for_more", "async": True, "parameters": {"type": "object", "properties": {}},
             "description": "The owner stopped in the middle of a sentence: it ends in 'and', 'um', 'the', 'because' or the like, or its end is missing. "
                            "Keeps the line quiet until they speak on. Call it in place of asking for the rest, and say nothing with it."}
WAIT_RULE = ("\n   People stop to think. When the owner's words end in the middle of a sentence, call wait_for_more and nothing else, and say nothing: not that you did not catch it, "
             "not that something was cut off, no question. When they have gone on, take what they said before and after the stop as one request.")
WENT_ON = {"status": "the owner is speaking on", "next": "Say nothing now. Listen to the end, then take all they said, before and after the stop, as one request."}
NOTHING_MORE = {"status": "the owner said nothing more", "next": "Ask in at most six words what they wanted to say."}
SENDS = {"send_to_task", "start_task", "relay_user_request"}
GOES_ON = {"status": "not sent yet", "reason": "The owner only paused in the middle of the sentence and is speaking on.",
           "next": "Say nothing now and listen. When they have finished, call this tool once, with the whole request: what they said before the pause and after it."}

FILL = "um umm uh uhh uhm hmm hm mm mhm er erm eh ehm äh ähm öh euh eee אה אמ אממ إم اه آه उम अं"
OPEN = {
"en": "and or but because so if when while that which who whose where whether than as the a an my your his its our their this these to of in on at for from with by into onto about like then also maybe please is are was were be i we they he she would should could can will want need between under over without until unless although though not just very more i'm it's we're there's i'd i'll let's",
"de": "und oder aber weil dass ob wenn als während damit sodass denn sondern der die das den dem des ein eine einen einem einer mein meine dein deine sein seine zu zum zur in im an am auf für von vom mit bei nach über unter durch gegen ohne bis um wie also dann auch vielleicht bitte ist sind war ich wir sie er es möchte soll kann will sehr mehr nicht welche welcher",
"es": "y e o u pero porque que si cuando mientras aunque como donde el la los las un una unos unas mi tu su sus al del a de en con por para sin sobre entre hasta desde hacia según también luego entonces quizás es son era yo muy más no se le lo",
"fr": "et ou mais parce que qu si quand lorsque puisque car donc comme dont où le la les l un une des du de d mon ma mes ton ta son sa ses ce cette ces au aux à en dans sur sous pour par avec sans chez vers entre alors aussi peut-être est sont je il elle nous très plus ne se qui",
"ar": "و أو لكن ولكن لأن أن إن إذا عندما بينما حتى التي الذي الذين من في على إلى عن مع بين هو هي هذا هذه ثم أيضا أيضًا كما قد لا ما كان كانت بعد قبل",
"he": "ו או אבל כי ש אם כאשר כש של את עם על אל מ ב ל בין עד אז גם זה זאת הוא היא הם לא יותר מאוד אשר כמו אחרי לפני אני אנחנו כדי",
"hi": "और या लेकिन क्योंकि कि अगर जब तो जो के का की को में से पर ने एक यह वह ये इस उस भी नहीं तक लिए साथ बहुत",
}
SETS = {k: set(v.split()) | set(FILL.split()) for k, v in OPEN.items()}


def unfinished(text: str, lang: str) -> bool:
    t = unicodedata.normalize("NFC", text.lower().replace("’", "'")).strip()
    if lang == "fr":
        t = re.sub(r"'(?=\W*$)", "", t).replace("'", " ")
    w = re.findall(r"[\w'\-\u0900-\u097f]+", t)
    if not w:
        return True
    if t.endswith("?"):
        return False       # "What is it in?" is whole
    return w[-1].strip("-'") in SETS.get(lang, SETS["en"]) or t.endswith(("-", "…", "..."))
