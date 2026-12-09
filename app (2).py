import datetime as dt
import streamlit as st
from dotenv import load_dotenv
load_dotenv()
import db, ai_engine as ai
from education import TOPICS, DISCLAIMER

st.set_page_config(page_title="NutriVision AI", page_icon="🥗", layout="wide")
db.init_db()

AGES = ["Under 13", "13-17", "18-64", "65+"]
DIETS = ["Vegetarian", "Vegan", "Halal", "Pescatarian", "No preference"]
LANGS = ["English", "Urdu", "Hindi", "Arabic", "Bengali", "Punjabi"]
ACTIVITY = ["Prefer not to say", "Mostly sitting", "Lightly active", "Very active"]

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito+Sans:wght@400;600;800&display=swap');
html, body, [class*="css"] {font-family:'Nunito Sans',sans-serif;}
:root {--g:#1F7A4D; --gl:#E8F5EE;}
.stApp {background:#FFFFFF;}
h1,h2,h3 {color:#14532D;}
.card {background:#fff;border:1px solid #D5EADD;border-radius:18px;padding:1.1rem 1.3rem;margin-bottom:1rem;box-shadow:0 2px 10px rgba(31,122,77,.07);}
.metric {background:var(--gl);border-radius:14px;padding:.8rem;text-align:center;}
.metric b {font-size:1.5rem;color:var(--g);display:block;}
.note {background:#FFF8E6;border-radius:12px;padding:.7rem 1rem;font-size:.9rem;}
div.stButton > button {background:var(--g);color:#fff;border-radius:12px;border:0;font-weight:600;}
div.stButton > button:hover {background:#14532D;color:#fff;}
section[data-testid="stSidebar"] {background:var(--gl);}
</style>""", unsafe_allow_html=True)

def rerun(): st.rerun()

# ---------- Auth ----------
def auth_page():
    st.title("🥗 NutriVision AI")
    st.caption("Photograph your meal. Learn what's in it.")
    t1, t2 = st.tabs(["Sign in", "Create profile"])
    with t1:
        n = st.text_input("Nickname", key="li_n"); p = st.text_input("PIN", type="password", key="li_p")
        if st.button("Sign in"):
            uid = db.login(n, p)
            if uid: st.session_state.uid = uid; rerun()
            else: st.error("Nickname or PIN is incorrect.")
    with t2:
        profile = profile_form("new")
        n = st.text_input("Nickname (this is your login)", key="new_n")
        p = st.text_input("PIN (4+ characters)", type="password", key="new_p")
        if st.button("Create profile"):
            try:
                st.session_state.uid = db.create_user(n, p, profile); rerun()
            except ValueError as e: st.error(str(e))
    st.markdown(f"<div class='note'>{DISCLAIMER}</div>", unsafe_allow_html=True)

def profile_form(k, cur=None):
    cur = cur or {}
    prof = {}
    prof["age_range"] = st.selectbox("Age range", AGES, index=AGES.index(cur.get("age_range", "18-64")), key=f"{k}_a")
    prof["diet_prefs"] = st.multiselect("Dietary preferences", DIETS, default=cur.get("diet_prefs", []), key=f"{k}_d")
    prof["allergies"] = [a.strip() for a in st.text_input("Food allergies (comma separated)", ", ".join(cur.get("allergies", [])), key=f"{k}_al").split(",") if a.strip()]
    prof["restrictions"] = st.text_input("Dietary restrictions (e.g. no pork, low salt as advised by your doctor)", cur.get("restrictions", ""), key=f"{k}_r")
    prof["activity"] = st.selectbox("Activity level (optional)", ACTIVITY, index=ACTIVITY.index(cur.get("activity", ACTIVITY[0])), key=f"{k}_ac")
    prof["language"] = st.selectbox("Preferred language", LANGS, index=LANGS.index(cur.get("language", "English")), key=f"{k}_l")
    return prof

# ---------- Rendering ----------
def show_result(res, profile):
    minor = ai.is_minor(profile)
    if not res.get("confident", True):
        st.warning(res.get("clarification_question") or "I couldn't identify this confidently. Can you tell me what it is?")
    st.subheader(res.get("meal_name", "Meal"))
    for it in res.get("items", []):
        extras = ", ".join(filter(None, [it.get("cooking_method"), *(it.get("sauces_toppings") or [])]))
        st.markdown(f"<div class='card'><b>{it.get('name')}</b> · {it.get('portion', '')}<br>"
                    f"<small>Likely: {', '.join(it.get('likely_ingredients', []))}"
                    f"{' · ' + extras if extras else ''}</small></div>", unsafe_allow_html=True)
    n = res.get("nutrition", {})
    fields = [("Protein", "protein_g", "g"), ("Carbs", "carbs_g", "g"), ("Fat", "fat_g", "g"), ("Fibre", "fiber_g", "g")]
    if not minor: fields.insert(0, ("Calories", "calories_kcal", "kcal"))
    cols = st.columns(len(fields))
    for c, (lbl, key, u) in zip(cols, fields):
        v = n.get(key)
        c.markdown(f"<div class='metric'><b>~{round(v)} {u}</b>{lbl}</div>" if v is not None else f"<div class='metric'><b>–</b>{lbl}</div>", unsafe_allow_html=True)
    if n.get("vitamins_minerals"): st.write("**Vitamins & minerals (estimated):** " + ", ".join(n["vitamins_minerals"]))
    if res.get("allergen_warnings"): st.error("Possible allergens: " + ", ".join(res["allergen_warnings"]))
    st.write("**Food groups:** " + ", ".join(res.get("food_groups", [])))
    st.write(res.get("balance_feedback", ""))
    if res.get("complement_ideas"): st.write("**Could complement this meal:** " + ", ".join(res["complement_ideas"]))
    st.markdown(f"<div class='note'>{res.get('accuracy_note') or 'Estimates from a photo are approximate.'} {DISCLAIMER}</div>", unsafe_allow_html=True)

# ---------- Pages ----------
def page_scan(uid, profile):
    st.header("Food scanner")
    src = st.radio("Photo source", ["Upload", "Camera"], horizontal=True)
    f = st.file_uploader("Food photo", type=["jpg", "jpeg", "png", "webp"]) if src == "Upload" else st.camera_input("Take a photo")
    note = st.text_input("Anything we should know? (optional, e.g. 'chicken biryani, one plate')")
    if f is not None:
        try: img, thumb = ai.prepare_image(f.getvalue())
        except Exception: st.error("That file couldn't be read as an image. Try a JPG or PNG."); return
        st.image(img, width=360)
        if st.button("Analyze meal"):
            with st.spinner("Analyzing…"):
                try: res = ai.analyze_food(img, profile, note)
                except RuntimeError as e: st.error(str(e)); return
                except Exception as e: st.error(f"The analysis failed. Please try again. ({type(e).__name__})"); return
            if res.get("confident", True):
                db.save_analysis(uid, dt.datetime.now().strftime("%Y-%m-%d %H:%M"), res, thumb)
            show_result(res, profile)

def page_history(uid, profile):
    st.header("Meal history")
    rows = db.list_analyses(uid)
    if not rows: st.info("No meals yet. Scan your first meal to see it here."); return
    for r in rows:
        with st.expander(f"{r['created_at']} · {r['result'].get('meal_name', 'Meal')}"):
            if r["thumb"]: st.image(r["thumb"], width=240)
            show_result(r["result"], profile)
            if st.button("Delete this entry", key=f"del{r['id']}"): db.delete_analysis(uid, r["id"]); rerun()

def page_learn():
    st.header("Nutrition education")
    for title, (body, why) in TOPICS.items():
        with st.expander(title): st.write(body); st.caption(why)

def page_ideas(uid, profile):
    st.header("Meal ideas")
    have = st.text_input("Ingredients you have (optional)")
    if st.button("Suggest meals"):
        with st.spinner("Thinking…"):
            try: st.session_state.ideas = ai.suggest_meals(profile, have)
            except Exception as e: st.error(f"Couldn't get suggestions ({type(e).__name__})."); 
    for i, idea in enumerate(st.session_state.get("ideas", [])):
        st.markdown(f"<div class='card'><b>{idea['name']}</b><br>{idea['description']}<br><small>{', '.join(idea.get('main_ingredients', []))}</small></div>", unsafe_allow_html=True)
        if st.button("Save", key=f"s{i}"): db.save_idea(uid, f"{idea['name']}: {idea['description']}"); st.toast("Saved")
    st.subheader("Saved ideas")
    for s in db.list_ideas(uid): st.write("• " + s)

def page_settings(uid, profile):
    st.header("Preferences & account")
    new = profile_form("set", profile)
    if st.button("Save preferences"): db.update_profile(uid, new); st.success("Saved."); 
    st.divider(); st.subheader("Delete account")
    st.caption("Permanently removes your profile, photos, analyses and saved ideas.")
    if st.checkbox("I understand this cannot be undone") and st.button("Delete my account and data"):
        db.delete_account(uid); st.session_state.clear(); rerun()

# ---------- Main ----------
uid = st.session_state.get("uid")
if not uid: auth_page(); st.stop()
profile = db.get_profile(uid)
if not profile: st.session_state.clear(); rerun()
with st.sidebar:
    st.markdown(f"### 🥗 NutriVision AI\nHi, {profile['nickname']}")
    page = st.radio("Menu", ["Scanner", "Meal history", "Learn", "Meal ideas", "Settings"], label_visibility="collapsed")
    if st.button("Sign out"): st.session_state.clear(); rerun()
{"Scanner": lambda: page_scan(uid, profile), "Meal history": lambda: page_history(uid, profile), "Learn": page_learn,
 "Meal ideas": lambda: page_ideas(uid, profile), "Settings": lambda: page_settings(uid, profile)}[page]()
