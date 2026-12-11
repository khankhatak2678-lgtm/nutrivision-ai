"""Gemini vision analysis, safety rules and allergy filtering."""
import io, json, os, re
from PIL import Image, ImageOps

MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
MINOR_RANGES = {"Under 13", "13-17"}

def is_minor(profile):
    return profile.get("age_range") in MINOR_RANGES

def prepare_image(file_bytes, max_side=1024):
    """Validate, fix orientation, strip EXIF/GPS metadata, downscale. Returns (PIL image, JPEG thumb bytes)."""
    img = Image.open(io.BytesIO(file_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((max_side, max_side))
    clean = Image.new("RGB", img.size); clean.paste(img)   # drops all metadata
    buf = io.BytesIO(); clean.save(buf, "JPEG", quality=80)
    return clean, buf.getvalue()

_CLIENT = None

def _client():
    global _CLIENT
    if _CLIENT is None:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set. Add it to your .env file or Colab secrets.")
        from google import genai
        _CLIENT = genai.Client(api_key=key)
    return _CLIENT

def _parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)

def _generate(contents):
    from google.genai import types
    resp = _client().models.generate_content(
        model=MODEL, contents=contents,
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.3))
    return _parse_json(resp.text)

def analysis_prompt(profile, user_note=""):
    minor = is_minor(profile)
    return f"""You are a nutrition educator. Analyze the food photo. Respond with JSON only:
{{"confident": bool, "clarification_question": str|null,
 "meal_name": str,
 "items": [{{"name": str, "likely_ingredients": [str], "portion": str, "cooking_method": str|null, "sauces_toppings": [str]}}],
 "nutrition": {{"calories_kcal": number|null, "protein_g": number|null, "carbs_g": number|null,
                "fat_g": number|null, "fiber_g": number|null, "vitamins_minerals": [str]}},
 "food_groups": [str], "balance_feedback": str, "complement_ideas": [str],
 "allergen_warnings": [str], "accuracy_note": str}}
Rules:
- If you cannot identify the food confidently, set confident=false and ask ONE clarification_question.
- All numbers are rough estimates from a photo; give ranges in portion text where unsure. Never claim exact weights, oils or values.
- Include South Asian dishes (biryani, daal, roti, karahi, nihari, samosa, etc.) when they fit.
- Never shame, never suggest skipping meals, fasting, restricting or dieting. Never diagnose.
- User allergies: {profile.get('allergies') or 'none declared'}. List any likely matching allergen in allergen_warnings. Complement ideas must never contain them.
- Dietary preferences/restrictions: {profile.get('diet_prefs') or 'none'}, {profile.get('restrictions') or 'none'}.
- {"The user is a MINOR: set calories_kcal to null and give no calorie targets or weight advice. Focus on balanced-eating education." if minor else "Calories are for adult educational use only; give no calorie targets, deficits or weight-loss advice."}
- Respond in: {profile.get('language', 'English')}.
User note: {user_note or 'none'}"""

def analyze_food(image, profile, user_note=""):
    result = _generate([analysis_prompt(profile, user_note), image])
    return sanitize_result(result, profile)

def sanitize_result(result, profile):
    """Enforce safety rules in code, independent of what the model returned."""
    if is_minor(profile):
        result.setdefault("nutrition", {})["calories_kcal"] = None
    result["complement_ideas"] = filter_allergens(result.get("complement_ideas", []), profile.get("allergies", []))
    return result

ALLERGEN_TERMS = {
    "peanut": ["peanut", "groundnut", "moongphali"], "tree nut": ["almond", "cashew", "walnut", "pistachio", "pecan", "hazelnut", "badam", "pista"],
    "milk": ["milk", "yogurt", "yoghurt", "dahi", "cheese", "paneer", "butter", "ghee", "cream", "lassi", "raita", "kheer"],
    "dairy": ["milk", "yogurt", "yoghurt", "dahi", "cheese", "paneer", "butter", "ghee", "cream", "lassi", "raita", "kheer"],
    "egg": ["egg", "anda", "omelette", "omelet"], "wheat": ["wheat", "roti", "chapati", "naan", "paratha", "bread", "atta", "pasta"],
    "gluten": ["wheat", "roti", "chapati", "naan", "paratha", "bread", "atta", "pasta", "barley", "semolina", "suji"],
    "soy": ["soy", "tofu", "edamame"], "fish": ["fish", "salmon", "tuna", "machli"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster"], "sesame": ["sesame", "til", "tahini"],
}

def _terms(allergy):
    a = allergy.lower().strip()
    out = {a}
    for key, words in ALLERGEN_TERMS.items():
        if key in a or a in key: out.update(words)
    return out

def conflicts_with_allergy(text, allergies):
    t = text.lower()
    return any(re.search(rf"\b{re.escape(w)}", t) for al in allergies if al.strip() for w in _terms(al))

def filter_allergens(items, allergies):
    return [i for i in items if not conflicts_with_allergy(i if isinstance(i, str) else json.dumps(i), allergies)]

def suggest_meals(profile, ingredients="", n=5):
    prompt = f"""Suggest {n} general, balanced meal ideas as JSON: [{{"name": str, "description": str, "main_ingredients": [str]}}].
Dietary preferences: {profile.get('diet_prefs') or 'none'}. Restrictions: {profile.get('restrictions') or 'none'}.
Allergies (NEVER include these or derivatives): {profile.get('allergies') or 'none'}.
Cultural preference: favour Pakistani and South Asian home cooking unless told otherwise. Available ingredients: {ingredients or 'any'}.
No weight-loss, calorie-restricted, fasting or extreme diets. Language: {profile.get('language', 'English')}."""
    ideas = _generate(prompt)
    return [i for i in ideas if not conflicts_with_allergy(json.dumps(i), profile.get("allergies", []))]
