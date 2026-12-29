"""Does what the voice just said claim a send, a start or a check? And the notes that put it right when no tool did that."""

from __future__ import annotations

import re

SENT_GRACE = 2.0                 # a tool call can come right after the words
SENT_RECENT = 45.0               # "yes, I sent it" soon after a real send is true
NOT_SENT = ("[SESSION EVENT] Check: nothing has gone out to any session or Bot since the owner last spoke. If you just told the owner that you "
            "sent, passed on, started or are sending something, call send_to_task or start_task now, then say in a few words that it had not gone out yet and "
            "now has. If you spoke about an earlier message, or wait for the owner's answer first, do not send anything.")
NOT_ANSWERED = ("[SESSION EVENT] Check: the question of task {id} is still open and nothing was sent to it since the owner last spoke. If the owner answered "
                "it, call send_to_task with task_id {id} and their answer now, then say in a few words, in the language you are speaking, that it had not gone "
                "out yet and now has. If they did not answer it, do nothing and say nothing.")
ANSWER_WINDOW, ANSWER_CHECKS = 180.0, 2   # how long after a question a reply without a send is suspicious, and how often one question is checked
NOT_BEGUN = ("[SESSION EVENT] Check: you told the owner that you are on something, but nothing has reached your work since they last spoke. If they asked for it, call "
             "send_to_task now with their words, and then say in a few words that you have begun. If they asked for nothing, do nothing and say nothing.")
_DOING = re.compile(r"\bi(?:'m| am)(?: already| right)? on it\b|\b(?:right away|working on it)\b"
                    r"|\bi(?:'ll| will)(?: now| just)? (?:get (?:right |started )?on|take care of|do (?:that|it)|fix|change|update|add|remove|look into|find out|start|sort)\b", re.I)
_SENT = re.compile(
    r"\b(?:i(?: just| already| also)* (?:sent|passed (?:\w+ ){0,4}(?:on|along)|forwarded|relayed|(?:told|asked) (?:the|your|it\b|them\b))"
    r"|(?:i(?:'ve| have|'ll| will|'m| am)|it(?:'s| is| has been)|message (?:is|was|has been))(?: just| now| also| already)* "
    r"(?:sen[dt]|sending|pass(?:ed|ing)? (?:\w+ ){0,4}(?:on|along)|forward(?:ed|ing)?|relay(?:ed|ing)?|(?:told|telling|tell|asked|asking|ask) (?:the|your|it\b|them\b)))", re.I)


_START = re.compile(r"\bi(?:'ve| have|'ll| will|'m| am)?(?: just| now| also| already)* start(?:ed|ing)? (?:a|an|the|that|another|new)\b[\w ]{0,24}\b(?:task|session)", re.I)
_CHECK = re.compile(r"\b(?:let me|i(?:'ll| will|'m| am)(?: just| now| also)*(?: going to)?) (?:check|look)(?:ing)?\b", re.I)
NOT_CHECKED = ("[SESSION EVENT] Check: you told the owner that you are checking something, but no tool was called since they last spoke, so nothing is "
               "being checked. Call the right tool now: read_session or list_open for how something stands, start_task or send_to_task for "
               "anything else. If you wait for the owner's answer first, do nothing.")


# The same claim in the other languages people call in. A miss is caught by the open question (see _unanswered), a false hit costs one note.
_SENT_ELSEWHERE = re.compile(
    r"(?:^|[\s،,])و?س?(?:[أاب]?بعتت?|[أا]رسلت?|[أا]?خبرت?|[أا]?بلغت?|حكيت|قلت|طلبت من) ?(?:له|لها|لهم|ه|ها|هم)(?=[\s،.,!]|$)"   # Arabic
    r"|(?:^|\s)(?:بعتت|[أا]رسلت)(?=[\s،.,!]|$)"
    r"|שלחתי|העברתי|עדכנתי אות|אמרתי ל(?:ו|ה|הם)\b|ביקשתי מ|\bאשלח|\bאעביר|אני (?:שולח|מעביר)"                                      # Hebrew
    r"|\bj'ai (?:\w+ )?(?:envoyé|transmis|prévenu)|\bje (?:lui|leur) (?:ai (?:\w+ )?)?(?:dit|dis|demandé|demande|envoie|envoyé|transmets|transmis)\b"  # French
    r"|\bje (?:l'|l[ea] |les )?(?:envoie|transmets)\b|\bje vais (?:(?:lui|leur|l[ea]|les) |l')*(?:envoyer|transmettre|dire|demander|prévenir)\b"
    r"|\bich habe\b.{0,60}\b(?:gesendet|geschickt|weitergegeben|weitergeleitet)|\bich (?:schicke|sende)\b"                       # German
    r"|\bich (?:leite|gebe)\b.{0,40}\bweiter\b|\bich werde\b.{0,60}\b(?:schicken|senden|weitergeben|weiterleiten)"
    r"|\bhe (?:enviado|mandado|pasado)\b|\b(?:envié|mandé|envío)\b|\bles? (?:he dicho|dije|digo|diré|aviso)\b|\bvoy a (?:enviar|mandar|pasar|decir)(?:le|lo|la|se)\w*"  # Spanish
    r"|\bho (?:\w+ )?(?:inviato|mandato|riferito)\b|\b(?:invio|invierò|manderò)\b|\bgli (?:ho detto|dico|dirò)\b"                  # Italian
    r"|\b(?:enviei|mandei|avisei)\b|\bvou (?:enviar|mandar|avisar)\b"                                                            # Portuguese
    r"|भेज (?:दिया|दी|रहा|रही|दूँगा|दूंगा)", re.I)
_SENTENCE = re.compile(r"[^.!?؟।\n]+[.!?؟।]*")


def is_asking(text: str) -> bool:
    return text.rstrip(" \"'”»)").endswith(("?", "؟"))


def claims_sent(text: str) -> bool:
    text = text.replace("\u2019", "'")
    return bool(_SENT.search(text) or _START.search(text)
                or any(_SENT_ELSEWHERE.search(s) for s in _SENTENCE.findall(text) if not is_asking(s)))


def claims_doing(text: str) -> bool:
    """For a voice that speaks as the one who does the work."""
    return bool(_DOING.search(text.replace("\u2019", "'")))


def claims_check(text: str) -> bool:
    return bool(_CHECK.search(text.replace("\u2019", "'")))
