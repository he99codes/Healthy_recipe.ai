"""
recipe_nlp/parser.py
────────────────────────────────────────────────────────────────
Stage 2a: NLP Recipe Parser
Parses recipe text using spaCy for:
  - Tokenization & sentence segmentation
  - Part-of-speech tagging
  - Dependency parsing
  - Named Entity Recognition (NER)

Identifies food entities, quantities, units, and cooking actions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any

from utils.config import config, NLPConfig
from utils.logger import logger


# ── Data Models ───────────────────────────────────────────────

@dataclass
class ParsedToken:
    """A single meaningful token from the recipe text."""
    text: str
    lemma: str
    pos: str          # NOUN, VERB, NUM, etc.
    dep: str          # nsubj, dobj, nummod, etc.
    is_food: bool = False
    is_quantity: bool = False
    is_unit: bool = False
    is_method: bool = False
    head_text: str = ""


@dataclass
class RawIngredientMention:
    """Raw structured mention of an ingredient before normalization."""
    food_token: str
    quantity_str: str = ""
    unit_str: str = ""
    method_str: str = ""
    sentence: str = ""


# ── Unit Vocabulary ───────────────────────────────────────────

UNIT_VOCAB = {
    # Volume
    "cup", "cups", "c",
    "tablespoon", "tablespoons", "tbsp", "tbs",
    "teaspoon", "teaspoons", "tsp",
    "fluid ounce", "fluid ounces", "fl oz",
    "liter", "liters", "litre", "litres", "l",
    "milliliter", "milliliters", "ml",
    "pint", "pints", "quart", "quarts", "gallon", "gallons",
    # Weight
    "gram", "grams", "g",
    "kilogram", "kilograms", "kg",
    "ounce", "ounces", "oz",
    "pound", "pounds", "lb", "lbs",
    # Count / other
    "piece", "pieces", "slice", "slices",
    "clove", "cloves", "head", "heads",
    "bunch", "bunches", "handful", "handfuls",
    "can", "cans", "jar", "jars", "package", "packages",
    "pinch", "dash", "sprinkle",
}

# Unhealthy ingredients flag list
HIGH_RISK_INGREDIENTS = {
    "butter", "lard", "shortening", "margarine",
    "heavy cream", "double cream", "cream cheese",
    "bacon", "sausage", "hot dog",
    "white sugar", "corn syrup", "high fructose corn syrup",
    "salt", "msg",
    "mayonnaise", "ranch", "blue cheese dressing",
}

HEALTHY_INGREDIENTS = {
    "spinach", "kale", "broccoli", "cauliflower", "carrot",
    "apple", "banana", "berries", "blueberry", "strawberry",
    "salmon", "tuna", "sardine",
    "quinoa", "oats", "oatmeal", "brown rice",
    "lentil", "chickpea", "black bean", "kidney bean",
    "almond", "walnut", "flaxseed", "chia seed",
    "olive oil", "avocado",
    "greek yogurt", "cottage cheese",
}


class RecipeParser:
    """
    spaCy-based recipe text parser.

    Uses linguistic analysis to identify:
    - Food ingredient tokens (nouns preceded by quantities/units)
    - Numeric quantities (numbers + fractions)
    - Measurement units
    - Cooking method verbs and adjectives
    """

    def __init__(self, cfg: NLPConfig = None):
        self.cfg = cfg or config.nlp
        self._nlp = None

    def _load_nlp(self):
        """Lazy-load spaCy model."""
        if self._nlp is None:
            try:
                import spacy
                logger.info(f"Loading spaCy model: {self.cfg.spacy_model}")
                self._nlp = spacy.load(self.cfg.spacy_model)
                logger.info("spaCy model loaded.")
            except OSError:
                raise OSError(
                    f"spaCy model '{self.cfg.spacy_model}' not found. "
                    f"Run: python -m spacy download {self.cfg.spacy_model}"
                )
        return self._nlp

    def parse(self, text: str) -> List[ParsedToken]:
        """
        Parse recipe text and return list of annotated tokens.

        Args:
            text: Raw recipe text string.

        Returns:
            List of ParsedToken with linguistic annotations.
        """
        nlp = self._load_nlp()
        doc = nlp(text.lower())

        methods_lower = {m.lower() for m in self.cfg.cooking_methods}
        parsed_tokens = []

        for token in doc:
            if token.is_stop and not token.like_num:
                continue
            if token.is_punct or token.is_space:
                continue

            pt = ParsedToken(
                text=token.text,
                lemma=token.lemma_,
                pos=token.pos_,
                dep=token.dep_,
                head_text=token.head.text,
            )

            # Tag quantities (numbers and fractions)
            if token.like_num or self._is_fraction(token.text):
                pt.is_quantity = True

            # Tag units
            if token.text in UNIT_VOCAB or token.lemma_ in UNIT_VOCAB:
                pt.is_unit = True

            # Tag cooking methods
            if token.lemma_ in methods_lower or token.text in methods_lower:
                pt.is_method = True

            # Tag food nouns (heuristic: nouns not identified as units/quantities)
            if token.pos_ in ("NOUN", "PROPN") and not pt.is_unit:
                pt.is_food = True

            parsed_tokens.append(pt)

        logger.debug(f"Parsed {len(parsed_tokens)} meaningful tokens from recipe text.")
        return parsed_tokens

    def extract_sentences(self, text: str) -> List[str]:
        """Split recipe text into individual sentences/steps."""
        nlp = self._load_nlp()
        doc = nlp(text)
        return [sent.text.strip() for sent in doc.sents if sent.text.strip()]

    def _is_fraction(self, text: str) -> bool:
        """Check if text represents a fraction like '1/2', '3/4'."""
        return bool(re.match(r"^\d+/\d+$", text))

    def extract_raw_mentions(self, text: str) -> List[RawIngredientMention]:
        """
        Extract raw ingredient mentions using spaCy dependency parsing.

        Strategy:
        1. Find noun chunks (e.g., "2 cups of flour")
        2. Identify head noun as ingredient
        3. Look for nummod/quantmod dependencies for quantity
        4. Look for cooking method verbs in surrounding context
        """
        nlp = self._load_nlp()
        doc = nlp(text.lower())
        methods_lower = {m.lower() for m in self.cfg.cooking_methods}

        mentions = []
        sentence_texts = {sent: sent.text for sent in doc.sents}

        for chunk in doc.noun_chunks:
            head = chunk.root
            if head.pos_ not in ("NOUN", "PROPN"):
                continue
            if head.text in UNIT_VOCAB:
                continue

            # Find sentence for this chunk
            sent_text = ""
            for sent in doc.sents:
                if chunk.start >= sent.start and chunk.end <= sent.end:
                    sent_text = sent.text
                    break

            # Extract quantity and unit from children
            quantity_str = ""
            unit_str = ""
            for child in head.children:
                if child.dep_ in ("nummod", "quantmod") or child.like_num:
                    quantity_str = child.text
                elif child.text in UNIT_VOCAB or child.lemma_ in UNIT_VOCAB:
                    unit_str = child.text

            # Also scan the full chunk for numbers
            if not quantity_str:
                for token in chunk:
                    if token.like_num or self._is_fraction(token.text):
                        quantity_str = token.text
                        break

            # Find cooking method in surrounding sentence
            method_str = ""
            for token in doc:
                if abs(token.i - head.i) <= 10:  # within 10 tokens
                    if token.lemma_ in methods_lower or token.text in methods_lower:
                        method_str = token.text
                        break

            mention = RawIngredientMention(
                food_token=head.text,
                quantity_str=quantity_str,
                unit_str=unit_str,
                method_str=method_str,
                sentence=sent_text,
            )
            mentions.append(mention)

        return mentions
