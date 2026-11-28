"""Deterministic offline content engine.

This is **not** a language model and the platform never presents it as one.
It is a curated demo content library plus template logic, used when no LLM
credential is configured so that the end-to-end workflows (generation,
translation hand-off, accessibility packaging, assessment, adaptivity) can be
exercised and tested. Every result carries ``provider="offline-demo"`` and
``degraded=True`` so the UI can label it honestly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.ai.base import LLMResult, Usage

PROVIDER_NAME = "offline-demo"


@dataclass(frozen=True)
class TopicContent:
    title: str
    summary: str
    objectives: list[str]
    blocks: list[dict[str, Any]]
    questions: list[dict[str, Any]]
    key_terms: list[str]


def _b(
    block_type: str,
    heading: str,
    body: str,
    *,
    structured: dict | None = None,
    accessibility: dict | None = None,
) -> dict[str, Any]:
    return {
        "block_type": block_type,
        "heading": heading,
        "body": body,
        "structured": structured or {},
        "accessibility": accessibility or {},
    }


LIBRARY: dict[str, TopicContent] = {
    "photosynthesis": TopicContent(
        title="Photosynthesis: How Plants Make Their Own Food",
        summary=(
            "Plants use sunlight, water and carbon dioxide to make glucose and release oxygen. "
            "This lesson follows the journey of energy from sunlight into the food chain."
        ),
        objectives=[
            "State the word equation for photosynthesis.",
            "Identify the role of chlorophyll, stomata and the leaf.",
            "Explain why photosynthesis is the starting point of most food chains.",
            "Describe one experiment that shows light is needed for starch production.",
        ],
        blocks=[
            _b(
                "introduction",
                "Why this matters",
                "Every meal you eat can be traced back to a plant capturing sunlight. "
                "Rice, beans, maize and vegetables all store energy that plants first captured "
                "from the sun. Green plants are the entry point of almost every food chain on land.",
            ),
            _b(
                "explanation",
                "The word equation",
                "Photosynthesis is the process by which green plants make glucose from carbon dioxide "
                "and water, using light energy trapped by chlorophyll.\n\n"
                "carbon dioxide + water --(light energy, chlorophyll)--> glucose + oxygen\n\n"
                "The glucose is used for growth or stored as starch. The oxygen is released into the air.",
                structured={
                    "equation": "6CO2 + 6H2O -> C6H12O6 + 6O2",
                    "conditions": ["light energy", "chlorophyll"],
                },
            ),
            _b(
                "explanation",
                "Where it happens",
                "Most photosynthesis happens in the leaves. The leaf is thin and flat, which gives it a "
                "large surface area for absorbing light. Carbon dioxide enters through tiny pores called "
                "stomata. Water arrives through veins from the roots. Chlorophyll, the green pigment in "
                "chloroplasts, absorbs the light energy.",
                structured={
                    "structures": [
                        {"name": "leaf", "role": "large surface area to absorb light"},
                        {"name": "stomata", "role": "let carbon dioxide in and oxygen out"},
                        {"name": "chloroplast", "role": "contains chlorophyll, absorbs light energy"},
                        {"name": "vein", "role": "carries water from the roots"},
                    ]
                },
            ),
            _b(
                "diagram",
                "A labelled leaf",
                "The diagram shows a cross-section of a leaf: the upper surface with a waxy cuticle, "
                "a layer of palisade cells packed with chloroplasts, a spongy layer with air spaces, "
                "and stomata on the lower surface.",
                accessibility={
                    "alt_text": (
                        "Cross-section of a leaf. Top to bottom: waxy cuticle, upper epidermis, "
                        "a row of tall palisade cells containing green chloroplasts, a spongy layer "
                        "with air spaces, lower epidermis, and two stomata opening to the air."
                    ),
                    "long_description": (
                        "Light strikes the upper surface. Palisade cells near the top contain the most "
                        "chloroplasts because they receive the most light. Gases move in and out through "
                        "the stomata at the bottom."
                    ),
                    "text_alternative": "A table listing leaf structures and their roles is provided above.",
                },
            ),
            _b(
                "example",
                "Worked example: following the atoms",
                "A maize plant in a sunny field takes in 264 grams of carbon dioxide and 108 grams of "
                "water in one day. Where do the atoms go?\n\n"
                "1. The carbon atoms from carbon dioxide become the carbon atoms in glucose.\n"
                "2. The hydrogen atoms from water become the hydrogen atoms in glucose.\n"
                "3. The oxygen released comes from the water molecules, not from the carbon dioxide.",
                structured={"numerical_check": "6CO2 (264 g) + 6H2O (108 g) -> C6H12O6 (180 g) + 6O2 (192 g)"},
            ),
            _b(
                "activity",
                "Practical: the starch test",
                "Destarch a potted plant by keeping it in the dark for two days. Cover part of one leaf "
                "with foil. Leave the plant in sunlight for six hours. Boil the leaf in water, then in "
                "ethanol, rinse it and add iodine solution. The uncovered part turns blue-black; the "
                "covered part stays brown. This shows starch was made only where light reached the leaf.",
                structured={
                    "materials": ["potted plant", "foil", "ethanol", "iodine solution", "water bath"],
                    "safety": ["Ethanol is flammable: use a water bath, never a naked flame."],
                },
            ),
            _b(
                "exercise",
                "Check your understanding",
                "1. Write the word equation for photosynthesis.\n"
                "2. Name the green pigment that traps light.\n"
                "3. Explain why a plant kept in a dark cupboard soon stops growing.\n"
                "4. A leaf is painted with a thin layer of grease. Predict the effect on photosynthesis "
                "and explain your answer.",
            ),
            _b(
                "summary",
                "Key ideas",
                "Photosynthesis converts light energy into chemical energy stored in glucose. "
                "It needs carbon dioxide, water, chlorophyll and light. It releases oxygen. "
                "Almost all food chains begin with this process.",
            ),
            _b(
                "resources",
                "Where to go next",
                "Read the next lesson on respiration to see how glucose is broken down for energy. "
                "Ask your teacher for the leaf-structure worksheet if you want more practice labelling.",
            ),
        ],
        questions=[
            {
                "prompt": "Which gas do plants take in during photosynthesis?",
                "item_type": "multiple_choice",
                "options": ["Oxygen", "Carbon dioxide", "Nitrogen", "Hydrogen"],
                "correct_answer": {"value": "Carbon dioxide"},
                "explanation": "Carbon dioxide enters the leaf through the stomata.",
                "topic_tag": "inputs of photosynthesis",
            },
            {
                "prompt": "What is the green pigment that absorbs light energy called?",
                "item_type": "multiple_choice",
                "options": ["Glucose", "Chlorophyll", "Starch", "Cellulose"],
                "correct_answer": {"value": "Chlorophyll"},
                "explanation": "Chlorophyll inside chloroplasts absorbs light energy.",
                "topic_tag": "chlorophyll",
            },
            {
                "prompt": "Photosynthesis releases which gas into the air?",
                "item_type": "multiple_choice",
                "options": ["Carbon dioxide", "Nitrogen", "Oxygen", "Methane"],
                "correct_answer": {"value": "Oxygen"},
                "explanation": "Oxygen is released as a by-product of splitting water.",
                "topic_tag": "outputs of photosynthesis",
            },
            {
                "prompt": "Why does a leaf have a large, flat surface?",
                "item_type": "short_answer",
                "options": [],
                "correct_answer": {"keywords": ["light", "surface area", "absorb"]},
                "explanation": "A large flat surface absorbs more light for photosynthesis.",
                "topic_tag": "leaf structure",
            },
            {
                "prompt": "In the starch test, why is the plant kept in the dark first?",
                "item_type": "short_answer",
                "options": [],
                "correct_answer": {"keywords": ["destarch", "use up", "starch"]},
                "explanation": "Darkness makes the plant use up existing starch so any new starch must be new.",
                "topic_tag": "experimental design",
            },
        ],
        key_terms=["photosynthesis", "chlorophyll", "glucose", "carbon dioxide", "stomata", "starch"],
    ),
    "water cycle": TopicContent(
        title="The Water Cycle",
        summary=(
            "Water moves between the ocean, the air and the land through evaporation, condensation, "
            "precipitation and collection."
        ),
        objectives=[
            "Name the four main stages of the water cycle.",
            "Explain the difference between evaporation and condensation.",
            "Describe how the water cycle supplies a village well.",
        ],
        blocks=[
            _b(
                "introduction",
                "The same water, again and again",
                "The water in your cup has been around for billions of years. It has been in clouds, "
                "in rivers, in the sea and inside plants and animals. The water cycle is the journey it "
                "repeats.",
            ),
            _b(
                "explanation",
                "Four stages",
                "Evaporation: the sun heats water in oceans, lakes and rivers and it becomes vapour.\n"
                "Condensation: rising vapour cools and forms tiny droplets, which make clouds.\n"
                "Precipitation: droplets join and fall as rain, hail or snow.\n"
                "Collection: water gathers in rivers, lakes, soil and underground stores.",
                structured={
                    "stages": [
                        {"name": "evaporation", "driver": "heat from the sun"},
                        {"name": "condensation", "driver": "cooling at height"},
                        {"name": "precipitation", "driver": "gravity"},
                        {"name": "collection", "driver": "gravity and permeable ground"},
                    ]
                },
            ),
            _b(
                "diagram",
                "The cycle as a loop",
                "Arrows show water rising as vapour, cooling into cloud, falling as rain and flowing "
                "back to the sea.",
                accessibility={
                    "alt_text": (
                        "A loop diagram: sun heating the sea on the left, vapour arrows rising, "
                        "a cloud in the middle, rain falling onto hills on the right, and a river "
                        "returning to the sea."
                    ),
                    "text_alternative": "The four stages are listed in order in the explanation above.",
                },
            ),
            _b(
                "example",
                "A village well",
                "Rain falls on the hills above a village. Some water runs into streams, and some sinks "
                "into the ground until it reaches a layer of rock it cannot pass. That stored water is "
                "the aquifer a well is dug into. If the village pumps faster than rain refills it, the "
                "well dries up.",
                structured={"cause_effect": "rainfall -> infiltration -> aquifer -> well"},
            ),
            _b(
                "activity",
                "Make a mini water cycle",
                "Put warm water in a bowl, cover it tightly with cling film and place a small weight in "
                "the middle. Leave it in the sun. Water vapour condenses on the film, and drops collect "
                "and fall from the middle.",
            ),
            _b(
                "summary",
                "Key ideas",
                "Water is recycled, not used up. Heat drives evaporation, cooling drives condensation, "
                "and gravity drives precipitation and collection.",
            ),
        ],
        questions=[
            {
                "prompt": "Which process turns liquid water into water vapour?",
                "item_type": "multiple_choice",
                "options": ["Condensation", "Evaporation", "Precipitation", "Collection"],
                "correct_answer": {"value": "Evaporation"},
                "explanation": "Heat gives water molecules enough energy to escape as vapour.",
                "topic_tag": "evaporation",
            },
            {
                "prompt": "Clouds form because water vapour...",
                "item_type": "multiple_choice",
                "options": ["heats up", "cools and condenses", "freezes solid", "becomes oxygen"],
                "correct_answer": {"value": "cools and condenses"},
                "explanation": "Cooling at height makes vapour condense into droplets.",
                "topic_tag": "condensation",
            },
            {
                "prompt": "Why can a well run dry even though it rains every year?",
                "item_type": "short_answer",
                "options": [],
                "correct_answer": {"keywords": ["faster", "refill", "pump", "aquifer"]},
                "explanation": "Extraction faster than recharge empties the aquifer.",
                "topic_tag": "groundwater",
            },
        ],
        key_terms=["evaporation", "condensation", "precipitation", "collection", "aquifer"],
    ),
    "fractions": TopicContent(
        title="Understanding Fractions",
        summary="A fraction names equal parts of a whole, and equivalent fractions name the same amount.",
        objectives=[
            "Name the numerator and denominator of a fraction.",
            "Recognise equivalent fractions.",
            "Compare two fractions with different denominators.",
        ],
        blocks=[
            _b(
                "introduction",
                "Sharing a loaf",
                "Four friends share one loaf of bread equally. Each gets one quarter. The number below "
                "the line tells you how many equal parts the whole was cut into; the number above tells "
                "you how many parts you have.",
            ),
            _b(
                "explanation",
                "Numerator and denominator",
                "In 3/4, the denominator 4 says the whole is split into four equal parts. The numerator 3 "
                "says three of those parts are taken. A fraction is only valid when the parts are equal.",
                structured={"numerator": "3", "denominator": "4", "meaning": "three of four equal parts"},
            ),
            _b(
                "example",
                "Equivalent fractions",
                "Cut the same loaf into eight equal slices. Two slices is the same amount as one quarter: "
                "2/8 = 1/4. Multiplying numerator and denominator by the same number never changes the "
                "amount, only the size of the pieces.",
                structured={"worked": "1/4 = (1x2)/(4x2) = 2/8"},
            ),
            _b(
                "diagram",
                "Bar models",
                "Two identical bars, one divided into four parts with one shaded, one divided into eight "
                "parts with two shaded.",
                accessibility={
                    "alt_text": (
                        "Two equal bars. The first is divided into four parts with the first part shaded. "
                        "The second is divided into eight parts with the first two shaded. The shaded "
                        "lengths are the same."
                    )
                },
            ),
            _b(
                "exercise",
                "Practice",
                "1. Which is larger, 2/3 or 3/5? Show your reasoning.\n"
                "2. Write two fractions equivalent to 3/4.\n"
                "3. A tank is 2/5 full. After adding 12 litres it is 3/5 full. How much does the tank hold?",
            ),
            _b("summary", "Key ideas", "Equal parts only. Same value, different names: equivalent fractions."),
        ],
        questions=[
            {
                "prompt": "In the fraction 5/8, which number is the denominator?",
                "item_type": "multiple_choice",
                "options": ["5", "8", "13", "3"],
                "correct_answer": {"value": "8"},
                "explanation": "The denominator is below the line and shows the number of equal parts.",
                "topic_tag": "fraction notation",
            },
            {
                "prompt": "Which fraction is equivalent to 2/3?",
                "item_type": "multiple_choice",
                "options": ["4/6", "3/2", "2/6", "5/6"],
                "correct_answer": {"value": "4/6"},
                "explanation": "Multiply numerator and denominator by 2.",
                "topic_tag": "equivalent fractions",
            },
            {
                "prompt": "Which is larger: 2/3 or 3/5?",
                "item_type": "multiple_choice",
                "options": ["2/3", "3/5", "They are equal", "Cannot tell"],
                "correct_answer": {"value": "2/3"},
                "explanation": "2/3 = 10/15 and 3/5 = 9/15.",
                "topic_tag": "comparing fractions",
            },
        ],
        key_terms=["numerator", "denominator", "equivalent", "whole", "equal parts"],
    ),
    "newton's laws": TopicContent(
        title="Newton's Three Laws of Motion",
        summary="Three rules that connect force, mass and motion.",
        objectives=[
            "State each of Newton's three laws.",
            "Apply the second law to calculate force, mass or acceleration.",
            "Identify action-reaction pairs in everyday situations.",
        ],
        blocks=[
            _b(
                "introduction",
                "Why things move",
                "A ball stays still until you kick it. A moving trolley keeps rolling until friction "
                "slows it. Newton described these patterns in three laws that still guide engineers today.",
            ),
            _b(
                "explanation",
                "The three laws",
                "First law: an object stays at rest or moves at constant velocity unless a resultant "
                "force acts on it.\n"
                "Second law: resultant force = mass x acceleration (F = ma).\n"
                "Third law: for every action there is an equal and opposite reaction.",
                structured={"formula": "F = m * a", "units": {"F": "newton", "m": "kilogram", "a": "m/s^2"}},
            ),
            _b(
                "example",
                "Worked calculation",
                "A trolley of mass 4 kg is pushed with a resultant force of 12 N.\n"
                "a = F / m = 12 / 4 = 3 m/s^2.",
                structured={"numerical_check": "12 N / 4 kg = 3 m/s^2"},
            ),
            _b(
                "diagram",
                "Free-body diagram",
                "A box on a table with weight acting down and the normal force acting up, equal in size.",
                accessibility={
                    "alt_text": "A box on a horizontal table. An arrow labelled weight points down from the centre; an equal arrow labelled normal force points up.",
                },
            ),
            _b(
                "summary",
                "Key ideas",
                "No resultant force means no change in motion. Force causes acceleration, not motion itself. "
                "Forces always come in pairs acting on different objects.",
            ),
        ],
        questions=[
            {
                "prompt": "A 5 kg object accelerates at 2 m/s^2. What is the resultant force?",
                "item_type": "multiple_choice",
                "options": ["2.5 N", "7 N", "10 N", "20 N"],
                "correct_answer": {"value": "10 N"},
                "explanation": "F = ma = 5 x 2 = 10 N.",
                "topic_tag": "second law",
            },
            {
                "prompt": "Which law explains why a rocket moves forward as gas is pushed backward?",
                "item_type": "multiple_choice",
                "options": ["First law", "Second law", "Third law", "None of them"],
                "correct_answer": {"value": "Third law"},
                "explanation": "The action on the gas has an equal and opposite reaction on the rocket.",
                "topic_tag": "third law",
            },
        ],
        key_terms=["force", "mass", "acceleration", "inertia", "resultant force"],
    ),
    "digestive system": TopicContent(
        title="The Human Digestive System",
        summary="How food is broken down, absorbed and the waste removed.",
        objectives=[
            "Order the organs food passes through.",
            "Explain the role of enzymes in digestion.",
            "Describe how the small intestine is adapted for absorption.",
        ],
        blocks=[
            _b(
                "introduction",
                "From plate to cell",
                "Your cells cannot use a piece of yam directly. Digestion breaks large food molecules "
                "into small ones that can pass into the blood.",
            ),
            _b(
                "explanation",
                "The journey",
                "Mouth (chewing, amylase) -> oesophagus (peristalsis) -> stomach (acid, protease) -> "
                "small intestine (further enzymes, absorption) -> large intestine (water absorption) -> "
                "rectum and anus (egestion).",
                structured={
                    "organs": [
                        {"name": "mouth", "role": "chewing and amylase start starch digestion"},
                        {"name": "stomach", "role": "acid and protease begin protein digestion"},
                        {"name": "small intestine", "role": "enzymes finish digestion, villi absorb nutrients"},
                        {"name": "large intestine", "role": "absorbs water, forms faeces"},
                    ]
                },
            ),
            _b(
                "explanation",
                "Villi",
                "The small intestine wall is folded into millions of villi. Each villus has a thin wall "
                "and a rich blood supply, giving a very large surface area for absorption.",
            ),
            _b(
                "diagram",
                "Villus structure",
                "A finger-shaped projection with a thin outer layer and a network of capillaries inside.",
                accessibility={
                    "alt_text": "A single finger-shaped villus projecting from the intestine wall, with a thin surface layer and a loop of blood capillaries inside.",
                },
            ),
            _b("summary", "Key ideas", "Mechanical and chemical digestion. Enzymes are specific. Surface area matters."),
        ],
        questions=[
            {
                "prompt": "Where is most water absorbed?",
                "item_type": "multiple_choice",
                "options": ["Stomach", "Small intestine", "Large intestine", "Mouth"],
                "correct_answer": {"value": "Large intestine"},
                "explanation": "The colon reabsorbs most water from indigestible residue.",
                "topic_tag": "large intestine",
            },
            {
                "prompt": "Why do villi increase absorption?",
                "item_type": "short_answer",
                "options": [],
                "correct_answer": {"keywords": ["surface area", "thin", "blood"]},
                "explanation": "Many villi create a large, thin, well-supplied surface.",
                "topic_tag": "absorption",
            },
        ],
        key_terms=["enzyme", "villus", "peristalsis", "absorption", "egestion"],
    ),
}

ALIASES = {
    "photosynthesis": "photosynthesis",
    "plant nutrition": "photosynthesis",
    "water cycle": "water cycle",
    "hydrological cycle": "water cycle",
    "fraction": "fractions",
    "fractions": "fractions",
    "equivalent fractions": "fractions",
    "newton": "newton's laws",
    "newton's laws": "newton's laws",
    "newtons laws": "newton's laws",
    "laws of motion": "newton's laws",
    "digestion": "digestive system",
    "digestive system": "digestive system",
    "human digestion": "digestive system",
}


def lookup(topic: str) -> TopicContent | None:
    key = re.sub(r"\s+", " ", topic.strip().lower())
    if key in LIBRARY:
        return LIBRARY[key]
    if key in ALIASES:
        return LIBRARY[ALIASES[key]]
    for alias, target in ALIASES.items():
        if alias in key:
            return LIBRARY[target]
    return None


def _degraded(payload: dict[str, Any]) -> LLMResult:
    return LLMResult(
        data=payload,
        provider=PROVIDER_NAME,
        model="curated-library-v1",
        usage=Usage(),
        degraded=True,
        fallback=False,
    )


def _scaffold(subject: str, topic: str, grade: str, objectives: list[str]) -> TopicContent:
    """Honest placeholder used when a topic is outside the curated library."""
    objective_list = objectives or [f"Describe the main ideas of {topic}"]
    note = (
        "OFFLINE PROVIDER: this block is a structural scaffold. No subject-specific facts were "
        "generated because no language model is configured. Configure OPENAI_API_KEY (or another "
        "provider) to generate real content, or replace this block in the lesson editor."
    )
    return TopicContent(
        title=f"{topic.title()} ({subject})",
        summary=f"A grade {grade} lesson on {topic}, built as a reviewable scaffold.",
        objectives=objective_list,
        blocks=[
            _b("introduction", "Introduction", note),
            _b("objectives", "Learning objectives", "\n".join(f"- {o}" for o in objective_list)),
            _b(
                "explanation",
                "Core explanation",
                "Write or generate the main explanation here. Include one worked example and one "
                "everyday analogy so learners can connect the idea to what they already know.",
            ),
            _b(
                "diagram",
                "Visual support",
                "Add a diagram and describe it in words so blind and low-vision learners receive the "
                "same information.",
                accessibility={"alt_text": "Describe this diagram in one or two sentences."},
            ),
            _b("exercise", "Practice", "Add three practice questions that match the objectives."),
            _b("summary", "Summary", "Restate the three most important ideas in one sentence each."),
        ],
        questions=[
            {
                "prompt": f"Which statement best describes {topic}?",
                "item_type": "multiple_choice",
                "options": ["Option A", "Option B", "Option C", "Option D"],
                "correct_answer": {"value": "Option A"},
                "explanation": "Replace with a real question and explanation.",
                "topic_tag": topic,
            }
        ],
        key_terms=[],
    )


def generate_lesson(payload: dict[str, Any]) -> LLMResult:
    subject = payload.get("subject", "General")
    topic = payload.get("topic", "Untitled topic")
    grade = payload.get("grade_level", "6")
    objectives = [o for o in payload.get("objectives", []) if o]
    content = lookup(topic) or _scaffold(subject, topic, grade, objectives)

    merged_objectives = objectives or content.objectives
    blocks = list(content.blocks)
    if objectives:
        blocks.insert(
            1,
            _b("objectives", "Learning objectives", "\n".join(f"- {o}" for o in merged_objectives)),
        )

    data = {
        "title": content.title,
        "summary": content.summary,
        "objectives": merged_objectives,
        "blocks": blocks,
        "difficulty_notes": f"Written for grade {grade}; adjust vocabulary in the editor.",
        "assessment": {
            "title": f"Check your understanding: {content.title}",
            "instructions": "Answer every question. You may use a keyboard, a symbol board or a reply by selecting options.",
            "items": content.questions,
        },
        "resources": [
            {"title": "Curriculum textbook chapter", "kind": "reading", "note": "Use the chapter that matches this topic."},
        ],
        "generation": {
            "provider": PROVIDER_NAME,
            "source": "curated_library" if lookup(topic) else "scaffold",
            "degraded": True,
            "note": (
                "Produced by ATHENA's offline content engine. Not model-generated. "
                "Teacher review is mandatory before publication."
            ),
        },
    }
    return _degraded(data)


def simplify_lesson(payload: dict[str, Any]) -> LLMResult:
    topic = payload.get("topic", "this topic")
    missed = payload.get("missed_concepts") or ["the main idea"]
    content = lookup(topic)
    steps = [
        f"Start with what you already know about {topic}.",
        "Read one short paragraph at a time and say the main idea in your own words.",
        "Use the worked example, then try a similar question without looking.",
    ]
    analogy = "Think of it like following a recipe: each step depends on the one before it."
    if content:
        analogy = f"Think of {content.key_terms[0] if content.key_terms else topic} as the key that unlocks the rest of the lesson."
    data = {
        "step_by_step": steps,
        "simpler_explanation": (
            f"Let us take {topic} slowly. The ideas you missed were: {', '.join(missed)}. "
            "Each one is a single small idea. We will look at one at a time."
        ),
        "worked_example": "Worked example placeholder: replace with a subject-specific example in the editor.",
        "analogy": analogy,
        "check_questions": [
            {
                "prompt": f"In one sentence, what is the main idea of {topic}?",
                "options": [],
                "correct_answer": {"keywords": []},
                "explanation": "A teacher reviews this answer.",
            }
        ],
        "generation": {"provider": PROVIDER_NAME, "degraded": True},
    }
    return _degraded(data)


def generate_assessment(payload: dict[str, Any]) -> LLMResult:
    topic = payload.get("topic", "the topic")
    content = lookup(topic)
    if content:
        items = content.questions
    else:
        items = _scaffold(payload.get("subject", "General"), topic, payload.get("grade_level", "6"), []).questions
    count = int(payload.get("count", len(items)))
    return _degraded({"items": items[:count], "generation": {"provider": PROVIDER_NAME, "degraded": True}})


def tutor_answer(payload: dict[str, Any]) -> LLMResult:
    """Extractive answer over the retrieved excerpts - real retrieval, no invented facts."""
    question = payload.get("question", "").strip()
    excerpts: list[str] = payload.get("excerpts", [])
    terms = {w for w in re.findall(r"[a-zà-ÿ0-9]{4,}", question.lower())}
    best_sentence = ""
    best_score = 0
    used: list[int] = []
    for index, excerpt in enumerate(excerpts):
        for sentence in re.split(r"(?<=[.!?])\s+", excerpt):
            score = sum(1 for t in terms if t in sentence.lower())
            if score > best_score:
                best_score = score
                best_sentence = sentence.strip()
                used = [index]
    if not best_sentence or best_score == 0:
        answer = (
            "I could not find that in your lesson. Try rephrasing the question, or ask your teacher "
            "during the next class."
        )
        confidence = "low"
    else:
        answer = (
            f"From your lesson: {best_sentence} "
            "Would you like me to show the part of the lesson this comes from?"
        )
        confidence = "medium" if best_score >= 3 else "low"
    return _degraded(
        {
            "answer": answer,
            "used_excerpts": used,
            "follow_up": "Can you explain it back to me in your own words?",
            "confidence": confidence,
            "generation": {"provider": PROVIDER_NAME, "degraded": True, "mode": "extractive"},
        }
    )


TRANSLATION_MARKERS = {
    "yo": {
        "photosynthesis": "ìṣẹ́-ìdàgbàsókè ewé",
        "water": "omi",
        "plant": "ohun ọ̀gbìn",
        "light": "ìmọ́lẹ̀",
        "leaf": "ewé",
        "the": "",
        "and": "àti",
        "is": "jẹ́",
        "of": "ti",
        "in": "ní",
    },
    "ha": {"water": "ruwa", "plant": "shuka", "light": "haske", "leaf": "ganye", "and": "da", "is": "ne"},
    "ig": {"water": "mmiri", "plant": "osisi", "light": "ìhè", "leaf": "akwụkwọ", "and": "na", "is": "bụ"},
    "fr": {
        "photosynthesis": "photosynthèse",
        "water": "eau",
        "plant": "plante",
        "light": "lumière",
        "leaf": "feuille",
        "the": "le",
        "and": "et",
        "is": "est",
        "of": "de",
        "in": "dans",
    },
    "sw": {"water": "maji", "plant": "mmea", "light": "mwanga", "leaf": "jani", "and": "na", "is": "ni"},
    "ar": {"water": "ماء", "plant": "نبات", "light": "ضوء", "leaf": "ورقة", "and": "و", "is": "هو"},
    "pcm": {"water": "wata", "plant": "plant", "light": "light", "leaf": "leaf", "and": "an", "is": "na"},
}


def translate_segments(payload: dict[str, Any]) -> LLMResult:
    """Word-level demo translation.

    Deliberately conservative: it substitutes known glossary terms and otherwise
    prefixes the segment marker, so a reviewer can immediately see that the text
    is NOT a genuine translation. It must never be published without review.
    """
    target = payload.get("target_language", "")
    segments = payload.get("segments", [])
    glossary = payload.get("glossary") or {}
    markers = TRANSLATION_MARKERS.get(target, {})

    out: list[dict[str, str]] = []
    for segment in segments:
        text = segment.get("text", "")
        translated = text
        for term, replacement in glossary.items():
            translated = re.sub(rf"\b{re.escape(term)}\b", replacement, translated, flags=re.IGNORECASE)
        for term, replacement in markers.items():
            translated = re.sub(rf"\b{re.escape(term)}\b", replacement, translated, flags=re.IGNORECASE)
        out.append({"key": segment.get("key", ""), "text": translated})

    return _degraded(
        {
            "segments": out,
            "notes": (
                "Offline demo translation: glossary terms were substituted only. "
                "This is not a fluent translation and must not be published without a human reviewer."
            ),
            "generation": {"provider": PROVIDER_NAME, "degraded": True, "mode": "glossary_substitution"},
        }
    )


def translation_qa(payload: dict[str, Any]) -> LLMResult:
    pairs = payload.get("pairs", [])
    issues: list[dict[str, str]] = []
    for pair in pairs:
        source_numbers = re.findall(r"\d+(?:[.,]\d+)?", pair.get("source", ""))
        target_numbers = re.findall(r"\d+(?:[.,]\d+)?", pair.get("target", ""))
        if source_numbers != target_numbers:
            issues.append(
                {
                    "key": pair.get("key", ""),
                    "type": "number_mismatch",
                    "detail": f"{source_numbers} became {target_numbers}",
                }
            )
        if not pair.get("target", "").strip():
            issues.append({"key": pair.get("key", ""), "type": "empty", "detail": "empty segment"})
    score = max(0.0, 1.0 - 0.2 * len(issues))
    return _degraded(
        {
            "score": score,
            "issues": issues,
            "verdict": "pass" if not issues else "needs_review",
            "generation": {"provider": PROVIDER_NAME, "degraded": True},
        }
    )


def structure_document(payload: dict[str, Any]) -> LLMResult:
    title = payload.get("title") or "Uploaded lesson"
    text = payload.get("document_text", "")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    blocks: list[dict[str, Any]] = []
    for index, para in enumerate(paragraphs[:40]):
        heading = None
        body = para
        first_line = para.split("\n")[0].strip()
        if len(first_line) <= 90 and len(paragraphs) > 1 and first_line.lower().rstrip(":") in {
            "introduction",
            "objectives",
            "learning objectives",
            "summary",
            "activity",
            "exercise",
            "examples",
            "resources",
        }:
            heading = first_line.rstrip(":")
            body = para[len(first_line) :].strip()
        block_type = "explanation"
        if heading:
            mapping = {
                "introduction": "introduction",
                "objectives": "objectives",
                "learning objectives": "objectives",
                "summary": "summary",
                "activity": "activity",
                "exercise": "exercise",
                "examples": "example",
                "resources": "resources",
            }
            block_type = mapping.get(heading.lower(), "explanation")
        if not heading and index == 0:
            block_type = "introduction"
        blocks.append(
            _b(block_type, heading, body, accessibility={"source": "uploaded_document"})
        )
    if not blocks:
        blocks = [_b("explanation", None, "The document did not contain extractable text.")]
    return _degraded(
        {
            "title": title,
            "summary": paragraphs[0][:280] if paragraphs else "",
            "objectives": [],
            "blocks": blocks,
            "warnings": [
                "Structure was inferred heuristically from the uploaded document. "
                "A teacher must review every block before publishing."
            ],
            "generation": {"provider": PROVIDER_NAME, "degraded": True, "mode": "heuristic"},
        }
    )
