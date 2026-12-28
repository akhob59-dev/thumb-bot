# -*- coding: utf-8 -*-
"""Unique hook engine for every upload: title, caption hook, description,
tags and thumbnail text - one video, one never-before-used package.

Every value is derived deterministically from the episode slug, then checked
against ``state/hook_ledger_<channel>.json`` so two episodes can never share a
title, description or thumbnail headline.  Thumbnail rendering and upload both
call :func:`assign`, so the text burned into the jpg is exactly the text that
goes to YouTube.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE / "state"

_ALIASES = {"1": "1", "science": "1", "sci": "1",
            "2": "2", "chess": "2",
            "3": "3", "bio": "3", "biography": "3"}


def channel_key(channel) -> str:
    key = str(channel or "1").strip().lower()
    return _ALIASES.get(key, key)


def _seed(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode("utf-8"))
               .hexdigest()[:16], 16)


def ledger_path(channel) -> Path:
    return STATE / f"hook_ledger_{channel_key(channel)}.json"


def load_ledger(channel) -> dict:
    p = ledger_path(channel)
    if not p.exists():
        return {"slugs": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("slugs"), dict):
            return data
    except Exception:                                       # noqa: BLE001
        pass
    return {"slugs": {}}


def _save_ledger(channel, data: dict) -> None:
    p = ledger_path(channel)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# --------------------------------------------------------------------------- #
#  themes
# --------------------------------------------------------------------------- #
# key, thumbnail badge, title-case label, extra search tag
THEMES = (
    ("mateIn2", "MATE IN 2", "Mate in 2", "mate in 2"),
    ("mateIn3", "MATE IN 3", "Mate in 3", "mate in 3"),
    ("mateIn4", "MATE IN 4", "Mate in 4", "mate in 4"),
    ("mateIn5", "MATE IN 5", "Mate in 5", "mate in 5"),
    ("smotheredMate", "SMOTHERED MATE", "Smothered Mate", "smothered mate"),
    ("backRankMate", "BACK RANK MATE", "Back-Rank Mate", "back rank mate"),
    ("epauletteMate", "EPAULETTE MATE", "Epaulette Mate", "epaulette mate"),
    ("fork", "FORK", "Fork", "chess fork"),
    ("pin", "PIN", "Pin", "chess pin"),
    ("skewer", "SKEWER", "Skewer", "chess skewer"),
    ("sacrifice", "SACRIFICE", "Sacrifice", "chess sacrifice"),
    ("discoveredAttack", "DISCOVERED ATTACK", "Discovered Attack",
     "discovered attack"),
    ("deflection", "DEFLECTION", "Deflection", "deflection tactic"),
    ("attraction", "ATTRACTION", "Attraction", "attraction tactic"),
    ("promotion", "PROMOTION", "Promotion", "pawn promotion"),
    ("endgame", "ENDGAME", "Endgame", "chess endgame"),
    ("opening", "OPENING", "Opening", "chess opening"),
    ("kingsideAttack", "KINGSIDE ATTACK", "Kingside Attack",
     "kingside attack"),
    ("crushing", "CRUSHING", "Crushing Attack", "crushing attack"),
    ("middlegame", "MIDDLEGAME", "Middlegame", "chess middlegame"),
)
_NO_THEME = ("puzzle", "CHESS PUZZLE", "Chess Puzzle", "chess tactics")


def _theme_for(themes) -> tuple:
    seen = set(themes or ())
    for row in THEMES:
        if row[0] in seen:
            return row
    return _NO_THEME


# --------------------------------------------------------------------------- #
#  chess
# --------------------------------------------------------------------------- #
def _chess_part(script: dict) -> int:
    """Same episode number chess_factory stamps on the thumbnail."""
    slug = str(script.get("slug", ""))
    stem = re.sub(r"_short\d*$", "", slug)
    try:
        import channels as channel_profiles
        folder = Path(channel_profiles.profile("2")["content"])
    except Exception:                                       # noqa: BLE001
        folder = HERE / "content_chess"
    def order(s: str) -> int:
        digits = re.sub(r"\D", "", s)
        return int(digits) if digits else 0
    longs = sorted((p.stem for p in folder.glob("*.json")
                    if "_short" not in p.stem), key=order)
    try:
        return longs.index(stem) + 1
    except ValueError:
        return 0


def _short_index(slug: str) -> int:
    m = re.search(r"_short(\d*)$", slug)
    if not m:
        return 0
    return int(m.group(1)) if m.group(1) else 1


def chess_features(script: dict, part: int | None = None) -> dict:
    slug = str(script.get("slug", ""))
    pzs = script.get("puzzles") or []
    first = pzs[0] if pzs else {}
    fen = str(first.get("fen", "8/8/8/8/8/8/8/8 w - - 0 1"))
    fields = fen.split()
    side = "White" if len(fields) > 1 and fields[1] == "w" else "Black"
    all_themes = set()
    for pz in pzs:
        all_themes.update(pz.get("themes") or ())
    theme_key, badge, theme_label, theme_tag = _theme_for(
        first.get("themes") or all_themes)
    ratings = [int(p.get("rating") or 0) for p in pzs if p.get("rating")]
    short_idx = _short_index(slug)
    if part is None:
        part = _chess_part(script)
    return {
        "slug": slug,
        "part": int(part or 0),
        "short": short_idx > 0,
        "short_idx": short_idx,
        "n": len(pzs) if pzs else 1,
        "theme_key": theme_key,
        "badge": badge,
        "theme_label": theme_label,
        "theme_tag": theme_tag,
        "themes": all_themes,
        "side": side,
        "rating": int(first.get("rating") or 1500),
        "lo": min(ratings) if ratings else 0,
        "hi": max(ratings) if ratings else 0,
        "from_square": (first.get("uci") or [""])[0][:2],
    }


_CHESS_LONG_TITLES = (
    "Only 1% Spot This {theme} Move (Part {part})",
    "You Have 60 Seconds to Find This {theme} (Part {part})",
    "The {theme} Nobody Sees Coming (Part {part})",
    "{side} to Move — Solve This {theme} in One Look (Part {part})",
    "The Hidden {theme} That Breaks the King (Part {part})",
    "Can You Beat This {theme} Puzzle? (Part {part})",
    "This {theme} Is Rated {rating}. Can You Find It? (Part {part})",
    "{n} Chess Puzzles That Separate 1200 from 2000 (Part {part})",
    "Every Puzzle Here Has One {theme} (Part {part})",
    "Find the Only Move — {theme} Edition (Part {part})",
    "Stop Guessing: The {theme} Is Right There (Part {part})",
    "Grandmasters See It Instantly. Do You? (Part {part})",
    "99% Miss This Tactical Shot (Part {part})",
    "Your ELO Is About to Drop — {theme} Trap (Part {part})",
    "{side} to Move: The {theme} That Wins on the Spot (Part {part})",
    "{n} Puzzles, One Idea: {theme} (Part {part})",
    "Don't Blink — This {theme} Is Brutal (Part {part})",
    "The Board Is Lying to You (Part {part})",
    "Most Players Resign Here. Find the {theme} (Part {part})",
    "Rated {rating} — Can You See the {theme}? (Part {part})",
    "Three Moves Ahead: The {theme} Test (Part {part})",
    "The Quiet Move That Wins Everything (Part {part})",
    "Find the Checkmate Before It Finds You (Part {part})",
    "One Move Turns the Table — {theme} (Part {part})",
    "Your Daily Chess Trap: {theme} (Part {part})",
    "The {theme} They Miss Under Pressure (Part {part})",
    "Look Closer. The {theme} Is Hiding (Part {part})",
    "Beat the Position Before the Clock Does (Part {part})",
    "This Board Has One Secret: {theme} (Part {part})",
    "{n} Tactical Shots You Can't Unsee (Part {part})",
    "Only a {rating}-Rated Eye Spots This (Part {part})",
    "Think Fast — Can You Find the {theme}? (Part {part})",
    "The Move That Silences the Room (Part {part})",
    "Calculated in Seconds — {theme} (Part {part})",
    "The Pawn Move That Changes Everything (Part {part})",
    "{side} to Move — Find the {theme} (Part {part})",
)

_CHESS_SHORT_TITLES = (
    "Only 1% Spot This {theme} (Part {part})",
    "Can You Solve This in 60 Seconds? (Part {part})",
    "The {theme} Everyone Misses (Part {part})",
    "{side} to Move — Find the Only Move (Part {part})",
    "Spot the {theme} Before the Clock Runs Out (Part {part})",
    "One Position. One Move. {theme}. (Part {part})",
    "Wait for It — {theme} (Part {part})",
    "The {theme} That Breaks the Game (Part {part})",
    "This Short Will Improve Your Chess (Part {part})",
    "The Hanging Piece Is a Trap (Part {part})",
    "Look Again — The {theme} Is Right There (Part {part})",
    "Rated {rating}: Find the Best Move (Part {part})",
    "Stop Scrolling — Solve This Board (Part {part})",
    "Only a Grandmaster Sees This {theme} (Part {part})",
    "Find the Move in 3 Seconds (Part {part})",
    "Your Move — {theme} (Part {part})",
    "The Best Move Nobody Plays (Part {part})",
    "Wait... That's a {theme}? (Part {part})",
    "{theme} Alert — Solve It (Part {part})",
    "The Trap Behind the Trap (Part {part})",
)

_CHESS_THUMB_HOOKS = (
    "ONLY 1% SEE THIS {label}",
    "CAN YOU SPOT THE {theme}?",
    "FIND THE {theme} MOVE",
    "{side} TO MOVE — {label}",
    "NOBODY SEES THIS {theme}",
    "THE {theme} THAT WINS",
    "SPOT IT IN 10 SECONDS",
    "99% MISS THIS MOVE",
    "THIS {theme} IS INSANE",
    "THE MOVE THEY ALL MISSED",
    "SOLVE IT BEFORE TIME",
    "YOUR MOVE — FIND IT",
    "THE ONLY WINNING MOVE",
    "HIDDEN {theme} — FIND IT",
    "STOP SCROLLING — SOLVE IT",
    "CAN YOU BEAT THIS BOARD?",
    "GRANDMASTERS SEE IT INSTANTLY",
    "{label}?! PROVE IT",
    "THIS POSITION LOOKS LOST",
    "{side} STRIKES — FIND HOW",
    "ONLY A GENIUS SEES THIS",
    "ONE MOVE. GAME OVER.",
    "THE BOARD IS A TRAP",
    "SPOT THE KILL SHOT",
    "FIND IT IN 3 SECONDS",
    "HERE'S THE WINNING SHOT",
    "MOST PLAYERS GET THIS WRONG",
    "WAIT — THIS IS A {theme}?",
    "CHECK. MATE. NEXT.",
    "THE MOVE NOBODY PLAYS",
    "THIS {theme} BREAKS THE KING",
    "ARE YOU {rating} RATED?",
    "SOLVE THIS BEFORE YOU BLINK",
    "{label} — ONE WAY ONLY",
    "CAN YOU FIND THE {label}?",
    "THIS BOARD HIDES A {theme}",
    "THE TACTIC THAT WINS IT ALL",
    "FIND THE CHECKMATE NOW",
    "YOUR OPPONENT BLINKED. GO.",
    "ONE SQUARE. ONE MOVE. WIN.",
    "THE REAL QUESTION: {label}?",
    "SPOT THE {label} OR RESIGN",
    "DON'T MOVE UNTIL YOU SEE IT",
    "THIS IS A {rating} PUZZLE",
    "THE {theme} IS STARING AT YOU",
    "PROVE YOU'RE ABOVE {rating}",
    "WHAT'S THE ONLY MOVE?",
    "HIDDEN IN PLAIN SIGHT",
    "THE MOVE THAT SHOCKS EVERYONE",
)

_CHESS_DESC_OPENERS = (
    "Stop scrolling. This board is hiding one move that changes the whole game.",
    "Look at this position for five seconds. If you blink, you miss the {theme}.",
    "One move wins. Every other move loses. Do you see it?",
    "This is the kind of position that separates a good player from a great one.",
    "The pieces look calm. They are not. There is a {theme} waiting to happen.",
    "Most players see the obvious move. The winning move is a little quieter.",
    "Your opponent thinks the position is safe. Your next move proves otherwise.",
    "This position has one best move. Find it before you scroll past.",
    "A {rating}-rated puzzle with a {theme} that looks impossible until you see it.",
    "There is a reason this puzzle keeps showing up in tactics books.",
    "Do not guess. Calculate. The {theme} is right there on the board.",
    "This is a test of pattern recognition — and the clock starts now.",
    "Every piece on this board has a job. One of them has the winning job.",
    "The first idea is usually wrong. The second idea usually wins.",
    "This position rewards players who look one move deeper.",
    "It looks like nothing is happening. That is exactly when the trap snaps shut.",
    "A single {theme} turns a quiet position into a forced win.",
    "If you cannot find the move, ask yourself what your opponent is afraid of.",
    "Here is a puzzle that punishes lazy calculation.",
    "The difference between 1500 and 2000 is often one move like this.",
)

_CHESS_PITCHES = (
    "Inside: {n} positions, one after another, each with a single winning idea. "
    "Every board comes from a real game and is rated between {lo} and {hi}.",
    "This set is a ladder of {n} tactical puzzles. Each position has one best "
    "move, and the difficulty climbs from {lo} to {hi} without mercy.",
    "You get {n} boards, freshly picked positions, and one question on every "
    "screen: what is the only move that wins? Ratings run {lo} to {hi}.",
    "Here are {n} puzzles built around {theme}. Find the best move on each "
    "board; the rating range is {lo} to {hi}, so the last ones bite.",
    "No filler — just {n} positions and the {theme} ideas hiding inside them. "
    "The set is rated {lo} to {hi}.",
    "{n} boards. One best move each. The positions start around {lo} and climb "
    "to {hi}, so pace yourself.",
)

_CHESS_CTAS = (
    "Pause on each board, find your move, then keep playing to check yourself. "
    "Drop your answer for the first puzzle in the comments — the full solution "
    "is pinned after the next episode drops.",
    "Take your time on each position. Write your answer in the comments for "
    "Puzzle #1 before you look ahead; the solutions are posted with the next "
    "episode.",
    "Freeze the board, calculate the line to the end, then hit play. Comment "
    "your move for the first puzzle — answers go up with the next set.",
    "If you think you found it, comment the move and the idea behind it. The "
    "solutions land in the next episode's pinned comment.",
    "Watch, pause, solve. Share your first move in the comments, and subscribe "
    "so the next set of boards finds you.",
)

_CHESS_TAG_POOL = (
    "chess", "chess puzzles", "chess tactics", "tactics puzzle", "chess training",
    "mating patterns", "chess combination", "calculation", "solve chess",
    "grandmaster puzzles", "chess club", "chess improvement", "positional chess",
    "chess trap", "find the move", "chess shorts", "chess strategy", "tactics",
    "winning move", "chess lesson",
)

_CHESS_HASHTAG_POOL = (
    "#chess", "#chesstactics", "#chesspuzzles", "#tactics", "#chesstraining",
    "#endgame", "#calculation", "#chessclub", "#checkmate", "#chesscombo",
    "#chessplayer", "#brilliantmove", "#chesspuzzle", "#shorts",
)


def _crop_topic(topic: str, limit: int = 26) -> str:
    t = re.sub(r"\s+", " ", str(topic or "")).strip()
    if len(t) <= limit:
        return t
    words = t.split()
    out = ""
    for w in words:
        cand = f"{out} {w}".strip()
        if len(cand) > limit:
            break
        out = cand
    return out or t[:limit].rstrip()


def _fill_chess(tpl: str, f: dict) -> str:
    return tpl.format(label=f["badge"], theme=f["theme_label"],
                      THEME=f["theme_label"].upper(),
                      side=f["side"], SIDE=f["side"].upper(),
                      rating=f["rating"], part=f["part"], n=f["n"],
                      lo=f["lo"], hi=f["hi"])


def _chess_candidate(script: dict, f: dict, variant: int) -> dict:
    slug = f["slug"]
    rng = random.Random(_seed("chess", slug, variant))
    titles = _CHESS_SHORT_TITLES if f["short"] else _CHESS_LONG_TITLES
    start = _seed("title", slug, variant) % len(titles)
    suffix = ""
    if f["short"]:
        suffix = " #Shorts" if f["short_idx"] <= 1 \
            else f" #{f['short_idx']} #Shorts"
    title = None
    for k in range(len(titles)):
        tpl = titles[(start + k) % len(titles)]
        cand = _fill_chess(tpl, f) + suffix
        if len(cand) <= 100:
            title = cand
            break
    if title is None:
        title = (_fill_chess(titles[start % len(titles)], f) + suffix)[:100]

    hooks = _CHESS_THUMB_HOOKS
    h0 = _seed("thumb", slug, variant) % len(hooks)
    thumb = _fill_chess(hooks[(h0 + variant) % len(hooks)], f).upper()
    if len(thumb) > 44:
        # keep the badge phrase, drop the verbosity
        thumb = f"{f['badge']}: {f['theme_label'].upper()}"
    if variant >= len(hooks):
        thumb = f"{thumb} — P{f['part']}"

    # description
    opener = rng.choice(_CHESS_DESC_OPENERS).format(
        theme=f["theme_label"].lower(), rating=f["rating"])
    pitch = rng.choice(_CHESS_PITCHES).format(
        n=f["n"], lo=f["lo"], hi=f["hi"], theme=f["theme_label"].lower())
    cta = rng.choice(_CHESS_CTAS)
    theme_list = ", ".join(t[2] for t in THEMES if t[0] in f["themes"]) \
        or f["theme_label"]
    bullets = [
        f"• {f['n']} puzzle{'s' if f['n'] != 1 else ''} — one best move each",
        f"• First board: {f['side']} to move, rating {f['rating']}",
        f"• Themes inside: {theme_list}",
        f"• Rating range: {f['lo']}–{f['hi']}" if f["lo"] else "• Real-game positions",
    ]
    ep_line = f"Episode: Part {f['part']}" + (
        f" • Puzzle {f['short_idx']}" if f["short_idx"] > 1 else "")
    tags_pick = rng.sample(_CHESS_HASHTAG_POOL, 8)
    if f["short"] and "#shorts" not in tags_pick:
        tags_pick.append("#shorts")
    body = "\n\n".join([
        opener,
        f"{pitch}\n{ep_line}",
        "Inside:\n" + "\n".join(bullets),
        cta,
        "Made with AI assistance.",
        " ".join(dict.fromkeys(tags_pick)),
    ])
    description = body[:4900]

    # tags: base + theme vocabulary, order varied per episode
    tag_seed = list(_CHESS_TAG_POOL)
    tag_seed += [f["theme_tag"], f["theme_label"].lower(),
                 f["theme_label"].lower() + " puzzle", f["badge"].lower(),
                 f"{f['side'].lower()} to move", "chess puzzle",
                 "chess tactics puzzle", "mate in 2" if "MATE" in f["badge"] else "chess"]
    for t in THEMES:
        if t[0] in f["themes"]:
            tag_seed.extend([t[3], t[2].lower()])
    rng.shuffle(tag_seed)
    tags = list(dict.fromkeys(t.strip() for t in tag_seed if t.strip()))[:40]
    return {"title": title, "description": description, "tags": tags,
            "thumb_text": thumb, "hook": opener}


# --------------------------------------------------------------------------- #
#  science + biography
# --------------------------------------------------------------------------- #
def _topic_of(script: dict) -> str:
    topic = script.get("topic")
    if topic:
        return str(topic).strip()
    title = str(script.get("title", script.get("slug", "Topic")))
    for sep in (" — ", " – ", " | ", " - ", ": "):
        if sep in title:
            return title.split(sep)[0].strip()
    return title.strip()


_SCI_TITLES = (
    "What Nobody Tells You About {t}",
    "{t}: The Part They Skip in School",
    "Why {t} Is Not What You Think",
    "The Strange Truth About {t}",
    "How {t} Actually Works",
    "The Hidden Side of {t}",
    "What If {t} Disappeared Tomorrow?",
    "{t} — The Explanation That Changes Everything",
    "You've Been Wrong About {t}",
    "The Real Reason Behind {t}",
    "The Secret Science of {t}",
    "Why {t} Keeps Scientists Awake at Night",
    "{t} Explained Without the Textbook",
    "The Dark Side of {t}",
    "Is {t} More Dangerous Than You Think?",
    "The One Fact About {t} That Changes Everything",
    "Watch This Before You Judge {t}",
    "What {t} Does to Your Mind",
    "The Untold Story of {t}",
    "{t}: Myth vs Reality",
    "Scientists Finally Explained {t}",
    "The Truth About {t} Nobody Questions",
    "Why {t} Matters More Than You Think",
    "{t} — Everything You Were Never Told",
    "Could {t} Change the Future?",
    "The Weirdest Fact About {t}",
    "What Happens When You Understand {t}",
    "The Real {t} — No Filter",
    "Inside the Mind of {t}",
    "Stop Ignoring {t}",
)

_BIO_TITLES = (
    "{t}: The Untold Story Behind the Name",
    "How {t} Changed Everything",
    "The Rise of {t} — And What It Cost",
    "{t}: The Years Nobody Talks About",
    "The Real Life of {t}",
    "What Made {t} Different From Everyone Else",
    "{t} — From Nothing to History",
    "The Dark Side of {t}'s Success",
    "Who Was {t} Really?",
    "The Moment {t} Became a Legend",
    "{t}'s Greatest Secret",
    "The Price {t} Paid for Greatness",
    "Before the Fame: The Early Life of {t}",
    "The Decision That Made {t}",
    "Why {t} Still Matters",
    "The Last Years of {t}",
    "The Failure That Built {t}",
    "{t}: The Story They Don't Tell",
    "Inside the Mind of {t}",
    "The Unlikely Rise of {t}",
    "What {t} Understood Before Everyone Else",
    "{t} — The Making of a Legend",
    "The Hidden Struggles of {t}",
    "From Obscurity to History: {t}",
    "The Genius and the Chaos of {t}",
    "{t}: The Biography You Needed",
    "The Turning Point for {t}",
    "Everything They Told You About {t} Is Wrong",
)

_SCI_THUMBS = (
    "THE TRUTH ABOUT {T}",
    "THE REAL {T}",
    "WHY {T} MATTERS",
    "WHAT THEY HID ABOUT {T}",
    "{T}: THE PART THEY SKIP",
    "{T}: THE UNTOLD STORY",
    "STOP IGNORING {T}",
    "THE HIDDEN SIDE OF {T}",
    "{T} — NOBODY TOLD YOU",
    "WATCH THIS: {T}",
    "THE SECRET OF {T}",
    "IS {T} DANGEROUS?",
    "YOU WERE WRONG ABOUT {T}",
    "{T} CHANGES EVERYTHING",
    "THE COLD TRUTH ABOUT {T}",
    "INSIDE {T}",
    "{T} — THE REAL STORY",
    "WHAT IS {T} REALLY?",
    "{T}: MYTH VS REALITY",
    "THE GENIUS OF {T}",
)

_BIO_THUMBS = (
    "THE REAL {T}",
    "WHO WAS {T} REALLY?",
    "THE UNTOLD STORY OF {T}",
    "{T}: PRICE OF GREATNESS",
    "{T} — BEHIND THE LEGEND",
    "THE GENIUS OF {T}",
    "HOW {T} WON",
    "THE FALL OF {T}",
    "WHAT MADE {T} DIFFERENT",
    "{T}: THE YEARS NOBODY SAW",
    "WHY {T} STILL MATTERS",
    "THE SECRET LIFE OF {T}",
    "{T} — FROM NOTHING",
    "THE MOMENT {T} CHANGED",
    "INSIDE THE MIND OF {T}",
    "{T}: THE REAL STORY",
    "THE RISE OF {T}",
    "NOBODY BELIEVED IN {T}",
    "{T}: BEFORE THE FAME",
    "THE LEGEND OF {T}",
)

_SCI_DESC_OPENERS = (
    "Here is the part about {t} that gets left out of almost every explanation.",
    "You probably learned something about {t} that was only half true. This is the other half.",
    "The story of {t} is stranger than the short version you were taught.",
    "Everything about {t} makes more sense once you see what is happening underneath.",
    "This is the part of {t} that stays with you after the video ends.",
    "Most people get {t} backwards. Here is the version that actually holds up.",
    "There is a reason {t} keeps coming up in conversations about how the world works.",
    "Forget the textbook paragraph. This is what {t} really looks like up close.",
    "One idea explains {t} better than a hundred headlines.",
    "Nobody warned you that {t} would be this interesting.",
)

_BIO_DESC_OPENERS = (
    "The name {t} is remembered. The road that produced it is mostly forgotten.",
    "Before the legend, there was a person. This is the life of {t} as it actually happened.",
    "Most people know what {t} became. Few know what {t} had to survive to get there.",
    "The story of {t} is not a straight line. The detours are the point.",
    "Every biography of {t} leaves something out. This is the part that matters.",
    "{t} did not become a legend overnight. The early years explain the rest.",
    "What does it take to turn one life into history? Start with {t}.",
    "The real life of {t} is more complicated — and more human — than the myth.",
    "This is the story of {t}: the failures, the timing, and the decisions nobody applauded.",
    "Long before the fame, {t} was just a person making choices. Those choices changed everything.",
)

_SCI_CTAS = (
    "Stay to the end — the last part ties the whole thing together. "
    "Comment the one fact that surprised you most.",
    "If this changed how you see it, share the video with someone who still believes the old version.",
    "Subscribe for the next deep dive, and tell me in the comments what you want explained next.",
    "Rewatch the middle section if you need to — that is where the mechanism clicks.",
    "Follow the channel so the next episode finds you.",
)

_BIO_CTAS = (
    "Stay to the end. The final chapter is the one people always get wrong. "
    "Tell me in the comments which moment stood out to you.",
    "If this story stayed with you, share it with someone who needs to hear it.",
    "Subscribe for the next life story, and comment who you want covered next.",
    "Rewatch the turning point — it is the key to the whole life.",
    "Follow the channel so the next biography finds you.",
)

_SCI_HASHTAGS = (
    "#science", "#facts", "#psychology", "#education", "#learn", "#mind",
    "#explained", "#philosophy", "#brain", "#humanbehavior", "#documentary",
    "#interestingfacts", "#didyouknow", "#knowledge", "#shorts",
)

_BIO_HASHTAGS = (
    "#biography", "#history", "#lifestory", "#documentary", "#inspiration",
    "#biopic", "#success", "#story", "#legends", "#knowledge", "#facts",
    "#education", "#shorts",
)


def _non_chess_candidate(channel: str, script: dict, variant: int) -> dict:
    slug = str(script.get("slug", ""))
    topic = _topic_of(script)
    rng = random.Random(_seed(channel, slug, variant))
    is_short = "_short" in slug
    is_sci = channel == "1"
    titles = _SCI_TITLES if is_sci else _BIO_TITLES
    start = _seed("title", channel, slug, variant) % len(titles)
    suffix = " #Shorts" if is_short else ""
    title = None
    for k in range(len(titles)):
        cand = titles[(start + k) % len(titles)].format(t=topic) + suffix
        if len(cand) <= 100:
            title = cand
            break
    if title is None:
        title = (titles[start % len(titles)].format(t=topic) + suffix)[:100]

    thumbs = _SCI_THUMBS if is_sci else _BIO_THUMBS
    t_short = _crop_topic(topic, 24).upper()
    h0 = _seed("thumb", channel, slug, variant) % len(thumbs)
    thumb = thumbs[(h0 + variant) % len(thumbs)].format(T=t_short).upper()
    if variant >= len(thumbs):
        thumb = f"{thumb} {variant}"

    openers = _SCI_DESC_OPENERS if is_sci else _BIO_DESC_OPENERS
    ctas = _SCI_CTAS if is_sci else _BIO_CTAS
    hashes = _SCI_HASHTAGS if is_sci else _BIO_HASHTAGS
    opener = openers[(rng.randrange(len(openers)) + variant) % len(openers)] \
        .format(t=topic)
    cta = rng.choice(ctas)
    base = str(script.get("description", "")).strip()
    # the previous description carried its own trailing hashtag line; strip it
    kept = []
    for line in base.splitlines():
        s = line.strip()
        if s and s.startswith("#") and " " not in s:
            continue
        kept.append(line)
    base = "\n".join(kept).strip()
    if len(base) > 3600:
        base = base[:3600].rsplit(" ", 1)[0].rstrip() + "…"
    tags_pick = ["#" + str(t).replace(" ", "").replace("#", "")
                 for t in (script.get("tags") or [])]
    pool = list(hashes)
    rng.shuffle(pool)
    hashtags = list(dict.fromkeys(tags_pick[:4] + pool))[:8]
    if is_short and "#Shorts" not in hashtags:
        hashtags.append("#Shorts")
    caption = f"{opener} {cta.split('.')[0]}."
    description = "\n\n".join(
        x for x in (caption, base, cta, " ".join(hashtags)) if x)[:4900]

    base_tags = [str(t) for t in (script.get("tags") or [])]
    extra = [topic.lower(), f"{topic.lower()} explained", topic.lower() + " documentary",
             f"{topic.lower()} story", topic.lower() + " facts"]
    if is_short:
        extra.append("shorts")
    all_tags = list(dict.fromkeys([t.strip() for t in base_tags + extra
                                   if t and t.strip()]))
    rng.shuffle(all_tags[1:]) if len(all_tags) > 2 else None
    return {"title": title, "description": description,
            "tags": all_tags[:40], "thumb_text": thumb, "hook": caption}


# --------------------------------------------------------------------------- #
#  public API
# --------------------------------------------------------------------------- #
def _used_titles(channel: str, ledger: dict) -> set[str]:
    used = {str(v.get("title", "")).strip().lower()
            for v in ledger["slugs"].values() if v.get("title")}
    # old uploads (from before the engine existed) still own their titles
    try:
        import channels as channel_profiles
        p = Path(channel_profiles.profile(channel)["manifest"])
        if p.exists():
            man = json.loads(p.read_text(encoding="utf-8"))
            for u in (man.get("uploaded") or {}).values():
                if u.get("title"):
                    used.add(str(u["title"]).strip().lower())
    except Exception:                                       # noqa: BLE001
        pass
    return used


def _used_thumbs(ledger: dict) -> set[str]:
    return {str(v.get("thumb_text", "")).strip().upper()
            for v in ledger["slugs"].values() if v.get("thumb_text")}


def _used_descriptions(ledger: dict) -> set[str]:
    return {str(v.get("description", "")) for v in ledger["slugs"].values()
            if v.get("description")}


def assign(channel, script: dict, part: int | None = None,
           persist: bool = True) -> dict:
    """Return the lock-in metadata record for one episode, creating it once.

    The record is stored by slug in ``state/hook_ledger_<channel>.json``.
    Repeated calls for the same slug return the same record (so a re-render
    never changes the thumbnail text or the title).
    """
    ch = channel_key(channel)
    script = dict(script or {})
    slug = str(script.get("slug") or "").strip()
    if not slug:
        slug = "episode-" + hashlib.sha1(
            json.dumps(script, sort_keys=True, default=str).encode()).hexdigest()[:8]
        script["slug"] = slug
    ledger = load_ledger(ch)
    existing = ledger["slugs"].get(slug)
    if existing:
        return existing

    used_titles = _used_titles(ch, ledger)
    used_thumbs = _used_thumbs(ledger)
    used_descs = _used_descriptions(ledger)

    if ch == "2":
        features = chess_features(script, part)
        make = lambda v: _chess_candidate(script, features, v)   # noqa: E731
    else:
        features = {}
        make = lambda v: _non_chess_candidate(ch, script, v)     # noqa: E731

    picked = None
    for variant in range(400):
        cand = make(variant)
        t_key = cand["title"].strip().lower()
        h_key = cand["thumb_text"].strip().upper()
        d_key = cand["description"]
        if t_key in used_titles:
            continue
        if h_key in used_thumbs:
            continue
        if d_key in used_descs:
            continue
        picked = cand
        picked["variant"] = variant
        break
    if picked is None:                    # astronomically unlikely safety net
        picked = make(401)
        picked["title"] = (picked["title"][:86] + f" [{len(ledger['slugs'])+1}]")
        picked["thumb_text"] = (picked["thumb_text"][:30] +
                                f" {len(ledger['slugs'])+1}")
        picked["variant"] = 401

    record = {
        "slug": slug,
        "channel": ch,
        "title": picked["title"][:100],
        "description": picked["description"][:4900],
        "tags": picked["tags"][:40],
        "thumb_text": picked["thumb_text"],
        "hook": picked["hook"],
        "variant": picked["variant"],
    }
    if ch == "2":
        record.update({k: features[k] for k in
                       ("part", "theme_label", "badge", "side", "rating", "short")})
    ledger["slugs"][slug] = record
    if persist:
        _save_ledger(ch, ledger)
    return record


def metadata(channel, script: dict, part: int | None = None) -> dict:
    """Upload-ready view (title/description/tags/thumb_text)."""
    return assign(channel, script, part=part)


def thumb_text(channel, script: dict, part: int | None = None) -> str:
    return str(assign(channel, script, part=part).get("thumb_text", ""))


def thumbnail_extras(channel, script: dict, part: int | None = None) -> dict:
    """Badge/theme/side helpers for the chess thumbnail renderer."""
    info = assign(channel, script, part=part)
    if channel_key(channel) == "2":
        return chess_features(script, part if part is not None
                              else info.get("part"))
    return {}


if __name__ == "__main__":                                # tiny self-check
    import sys
    demo = json.loads((HERE / "content_chess" / "chess_part0008.json")
                      .read_text(encoding="utf-8"))
    rec = assign("2", demo, persist=False)
    print(json.dumps(rec, ensure_ascii=False, indent=2)[:1400])
    if len(sys.argv) > 1 and sys.argv[1] == "--dry":
        pass
