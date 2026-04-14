import streamlit as st
import json
import os
from datetime import datetime

# --- CONFIGURATION ---
DB_FILENAME = "tennis_database.json"

# --- SESSION STATE INITIALIZATION ---
def init_state():
    if 'initialized' not in st.session_state:
        st.session_state.update({
            'initialized': True,
            'screen': 'Menu',
            'history': [],          # Stores point-by-point analytics data
            'undo_stack': [],       # Stores snapshots of the score for instant undo
            'momentum_data': [0],   # Lightweight momentum tracking without Pandas
            'current_point': {},
            'step': 1,
            'sets_a': 0, 'sets_b': 0,
            'games_a': 0, 'games_b': 0,
            'pts_a': 0, 'pts_b': 0,
            'is_tiebreak': False,
            'match_name': '', 'p1_name': '', 'p2_name': '',
            'is_player_a_serving': True,
            'first_server_of_game': True,
            'confirm_end': False,
            'confirm_delete': False
        })

def nav(screen_name):
    st.session_state.screen = screen_name

def reset_match_state(p1_serves_first=True):
    st.session_state.update({
        'history': [],
        'undo_stack': [],
        'momentum_data': [0],
        'current_point': {},
        'step': 1,
        'sets_a': 0, 'sets_b': 0,
        'games_a': 0, 'games_b': 0,
        'pts_a': 0, 'pts_b': 0,
        'is_tiebreak': False,
        'is_player_a_serving': p1_serves_first,
        'first_server_of_game': p1_serves_first,
        'confirm_end': False
    })

# ==========================================
#             SCORING ENGINE (O(1) Time)
# ==========================================
def save_snapshot():
    """Saves the exact state of the score BEFORE a new point changes it."""
    ss = st.session_state
    snapshot = {
        'sets_a': ss.sets_a, 'sets_b': ss.sets_b,
        'games_a': ss.games_a, 'games_b': ss.games_b,
        'pts_a': ss.pts_a, 'pts_b': ss.pts_b,
        'is_tiebreak': ss.is_tiebreak,
        'is_player_a_serving': ss.is_player_a_serving,
        'first_server_of_game': ss.first_server_of_game,
        'momentum': ss.momentum_data[-1] if ss.momentum_data else 0
    }
    ss.undo_stack.append(snapshot)

def undo():
    ss = st.session_state
    if not ss.undo_stack: 
        return
    
    # Pop last state
    last_state = ss.undo_stack.pop()
    if ss.history: ss.history.pop()
    if len(ss.momentum_data) > 1: ss.momentum_data.pop()
    
    # Restore state
    ss.sets_a = last_state['sets_a']
    ss.sets_b = last_state['sets_b']
    ss.games_a = last_state['games_a']
    ss.games_b = last_state['games_b']
    ss.pts_a = last_state['pts_a']
    ss.pts_b = last_state['pts_b']
    ss.is_tiebreak = last_state['is_tiebreak']
    ss.is_player_a_serving = last_state['is_player_a_serving']
    ss.first_server_of_game = last_state['first_server_of_game']
    
    # Reset input wizard
    ss.step = 1
    ss.current_point = {}

def advance_score(winner):
    save_snapshot()
    ss = st.session_state
    
    # Update Momentum
    current_m = ss.momentum_data[-1]
    ss.momentum_data.append(current_m + 1 if winner == "Player A" else current_m - 1)

    if ss.is_tiebreak:
        if winner == "Player A": ss.pts_a += 1
        else: ss.pts_b += 1
        
        # Tiebreak serving logic (changes every odd total points)
        if (ss.pts_a + ss.pts_b) % 2 != 0:
            ss.is_player_a_serving = not ss.is_player_a_serving
            
        if ss.pts_a >= 7 and ss.pts_a - ss.pts_b >= 2: win_game("Player A")
        elif ss.pts_b >= 7 and ss.pts_b - ss.pts_a >= 2: win_game("Player B")
    else:
        if winner == "Player A":
            if ss.pts_a == 3 and ss.pts_b == 4: ss.pts_b = 3 # Ad-Out back to Deuce
            else: ss.pts_a += 1
        else:
            if ss.pts_b == 3 and ss.pts_a == 4: ss.pts_a = 3 # Ad-In back to Deuce
            else: ss.pts_b += 1
            
        if ss.pts_a >= 4 and ss.pts_a - ss.pts_b >= 2: win_game("Player A")
        elif ss.pts_b >= 4 and ss.pts_b - ss.pts_a >= 2: win_game("Player B")

def win_game(winner):
    ss = st.session_state
    if winner == "Player A": ss.games_a += 1
    else: ss.games_b += 1
    
    ss.pts_a = 0
    ss.pts_b = 0
    ss.is_tiebreak = False
    
    # Swap server for new game
    ss.first_server_of_game = not ss.first_server_of_game
    ss.is_player_a_serving = ss.first_server_of_game
    
    # Set resolution logic
    if ss.games_a == 6 and ss.games_b == 6: 
        ss.is_tiebreak = True
    elif ss.games_a >= 6 and ss.games_a - ss.games_b >= 2: 
        win_set("Player A")
    elif ss.games_b >= 6 and ss.games_b - ss.games_a >= 2: 
        win_set("Player B")

def win_set(winner):
    ss = st.session_state
    if winner == "Player A": ss.sets_a += 1
    else: ss.sets_b += 1
    ss.games_a = 0
    ss.games_b = 0

def get_point_display(p_a, p_b):
    ss = st.session_state
    if ss.is_tiebreak: return f"{p_a}"
    scores = {0: "00", 1: "15", 2: "30", 3: "40"}
    if p_a >= 3 and p_b >= 3:
        if p_a == p_b: return "40"
        elif p_a > p_b: return "AD"
        else: return "--"
    return scores.get(p_a, "00")

# ==========================================
#             CORE LOGIC
# ==========================================
def handle_tap(value):
    """Callback triggered directly by Streamlit buttons."""
    ss = st.session_state
    if ss.step == 1:
        ss.current_point['Serve_Result'] = value
        if value in ["Ace", "Double Fault", "Opp. Ace", "Opp. DF"]:
            ss.current_point['Point_Ender'] = "Serve Result"
            ss.current_point['Stroke_Type'] = "Serve"
            resolve_point()
        elif value == "Return Out":
            ss.current_point['Point_Ender'] = "Return Error"
            ss.step = 3
        elif value == "Let": 
            return # Let does nothing, wait for next serve
        else:
            ss.step = 2
            
    elif ss.step == 2:
        ss.current_point['Point_Ender'] = value
        if value in ["Opp. Error", "Opp. Winner"]:
            ss.current_point['Stroke_Type'] = "N/A"
            resolve_point()
        else:
            ss.step = 3
            
    elif ss.step == 3:
        ss.current_point['Stroke_Type'] = value
        ss.step = 4
        
    elif ss.step == 4:
        ss.current_point['Court_Zone'] = value
        resolve_point()

def resolve_point():
    ss = st.session_state
    sr = ss.current_point.get('Serve_Result')
    pe = ss.current_point.get('Point_Ender', '')
    
    ss.current_point['Server'] = "Player A" if ss.is_player_a_serving else "Player B"

    # Strict logic for determining point winner
    winner = "Player A"
    if sr in ["Double Fault", "Opp. Ace", "Return Out"]: winner = "Player B"
    elif sr in ["Ace", "Opp. DF"]: winner = "Player A"
    else:
        if pe in ["Winner", "Opp. Error"]: winner = "Player A"
        else: winner = "Player B"

    ss.current_point['Point_Winner'] = winner
    ss.history.append(ss.current_point.copy())
    
    # Calculate incremental score instead of full recalculation
    advance_score(winner)
    
    # Reset wizard
    ss.current_point = {}
    ss.step = 1

def save_match_to_db():
    ss = st.session_state
    a_serves = [p for p in ss.history if p['Server'] == "Player A"]
    a_1st_in = sum(1 for p in a_serves if p['Serve_Result'] in ["1st In", "Ace"])
    a_1st_pct = (a_1st_in / len(a_serves)) * 100 if a_serves else 0
    
    a_winners = sum(1 for p in ss.history if p.get('Point_Ender') == "Winner" or (p['Serve_Result'] == 'Ace' and p['Server'] == 'Player A'))
    a_ue = sum(1 for p in ss.history if p.get('Point_Ender') in ["Unforced Error", "Return Error"])
    a_fe = sum(1 for p in ss.history if p.get('Point_Ender') == "Forced Error")
    
    def calculate_rating(w, ue):
        total = w + ue
        return round((w / total) * 10, 1) if total > 0 else 5.0

    fh_w = sum(1 for p in ss.history if p.get('Stroke_Type') == 'Forehand' and p.get('Point_Ender') == 'Winner')
    fh_ue = sum(1 for p in ss.history if p.get('Stroke_Type') == 'Forehand' and p.get('Point_Ender') == 'Unforced Error')
    
    bh_w = sum(1 for p in ss.history if p.get('Stroke_Type') == 'Backhand' and p.get('Point_Ender') == 'Winner')
    bh_ue = sum(1 for p in ss.history if p.get('Stroke_Type') == 'Backhand' and p.get('Point_Ender') == 'Unforced Error')
    
    vol_w = sum(1 for p in ss.history if p.get('Stroke_Type') == 'Volley' and p.get('Point_Ender') == 'Winner')
    vol_ue = sum(1 for p in ss.history if p.get('Stroke_Type') == 'Volley' and p.get('Point_Ender') == 'Unforced Error')

    match_data = {
        "match_date": datetime.now().strftime('%Y-%m-%d %H:%M'),
        "match_name": ss.match_name,
        "player_a": ss.p1_name,
        "player_b": ss.p2_name,
        "total_points": len(ss.history),
        "analysis": {
            "a_1st_serve_pct": round(a_1st_pct, 1),
            "a_winners": a_winners,
            "a_unforced_errors": a_ue,
            "a_forced_errors": a_fe,
            "rating_fh": calculate_rating(fh_w, fh_ue),
            "rating_bh": calculate_rating(bh_w, bh_ue),
            "rating_volley": calculate_rating(vol_w, vol_ue)
        }
    }

    database = []
    if os.path.exists(DB_FILENAME):
        try:
            with open(DB_FILENAME, 'r') as file:
                database = json.load(file)
        except json.JSONDecodeError:
            pass # File empty or corrupted, start fresh

    database.append(match_data)
    with open(DB_FILENAME, 'w') as file: 
        json.dump(database, file, indent=4)
    
    st.success(f"Match '{ss.match_name}' saved to database!")
    ss.confirm_end = False
    nav("Menu")

# ==========================================
#             SCREEN RENDERERS
# ==========================================
def render_menu():
    st.markdown("<h1 style='text-align: center; font-size: 80px;'>🎾</h1>", unsafe_allow_html=True)
    st.markdown("<h2 style='text-align: center; color: #4CAF50;'>MATCH TRACKER PRO</h2>", unsafe_allow_html=True)
    st.write("")
    
    if st.button("▶ START MATCH", use_container_width=True): nav("Setup")
    if st.button("📊 VIEW STATS", use_container_width=True): nav("Stats")

def render_setup():
    st.title("Match Setup")
    ss = st.session_state
    
    ss.match_name = st.text_input("Match Name:", "Untitled Match")
    ss.p1_name = st.text_input("Your Name (Player A):", "Player A")
    ss.p2_name = st.text_input("Opponent's Name (Player B):", "Player B")
    
    st.markdown("### Who serves first?")
    col1, col2 = st.columns(2)
    
    if col1.button("I SERVE FIRST", use_container_width=True, type="primary"):
        reset_match_state(p1_serves_first=True)
        nav("Tracker")
        
    if col2.button("OPP. SERVES", use_container_width=True):
        reset_match_state(p1_serves_first=False)
        nav("Tracker")

    st.write("---")
    if st.button("Cancel", use_container_width=True): nav("Menu")

def render_stats():
    st.title("Match History")
    
    if not os.path.exists(DB_FILENAME):
        st.info("No matches recorded yet.")
    else:
        try:
            with open(DB_FILENAME, 'r') as file:
                database = json.load(file)
        except:
            database = []
            
        if not database:
            st.info("No match data found.")
        else:
            for m in reversed(database):
                analysis = m.get("analysis", {})
                st.subheader(f"{m.get('match_name')}")
                st.caption(f"{m.get('player_a')} vs {m.get('player_b')} | {m.get('match_date')}")
                
                st.text(f"Pts Played: {m.get('total_points')} | 1st Serve In: {analysis.get('a_1st_serve_pct')}%")
                st.text(f"Winners: {analysis.get('a_winners')} | UEs: {analysis.get('a_unforced_errors')} | FEs: {analysis.get('a_forced_errors')}")
                
                st.markdown("**--- STROKE RATINGS (0 to 10 Scale) ---**")
                st.text(f"Forehand: {analysis.get('rating_fh', 5.0)}/10\nBackhand: {analysis.get('rating_bh', 5.0)}/10\nVolley:   {analysis.get('rating_volley', 5.0)}/10")
                st.divider()

    st.write("")
    col1, col2 = st.columns(2)
    if col1.button("Back to Menu", use_container_width=True): nav("Menu")
    
    if not st.session_state.confirm_delete:
        if col2.button("🗑 DELETE DATA", use_container_width=True):
            st.session_state.confirm_delete = True
            st.rerun()
    else:
        st.warning("Permanently delete all history?")
        c1, c2 = st.columns(2)
        if c1.button("YES, DELETE", type="primary"):
            if os.path.exists(DB_FILENAME):
                os.remove(DB_FILENAME)
            st.session_state.confirm_delete = False
            st.rerun()
        if c2.button("CANCEL"):
            st.session_state.confirm_delete = False
            st.rerun()

def render_tracker():
    ss = st.session_state
    
    # End Match Overlay
    if ss.confirm_end:
        st.warning("Save this match to your database?")
        col1, col2 = st.columns(2)
        if col1.button("YES / CONFIRM", type="primary", use_container_width=True):
            save_match_to_db()
        if col2.button("NO / CANCEL", use_container_width=True):
            ss.confirm_end = False
            st.rerun()
        return 
    
    # Dashboard
    a_serve = "🎾 " if ss.is_player_a_serving else "   "
    b_serve = "🎾 " if not ss.is_player_a_serving else "   "
    pt_a = get_point_display(ss.pts_a, ss.pts_b)
    pt_b = get_point_display(ss.pts_b, ss.pts_a)

    st.markdown(f"### {a_serve}{ss.p1_name} &nbsp;|&nbsp; S:{ss.sets_a} G:{ss.games_a} P:{pt_a}")
    st.markdown(f"### {b_serve}{ss.p2_name} &nbsp;|&nbsp; S:{ss.sets_b} G:{ss.games_b} P:{pt_b}")
    
    # Momentum Chart (Native dictionary, fast execution)
    if len(ss.momentum_data) > 1:
        st.line_chart({"Momentum (+A / -B)": ss.momentum_data}, height=150)
    else:
        st.caption("Momentum chart will appear after the first point.")

    st.divider()
    
    # Input Area
    prompts = {1: "Serve / Return Result", 2: "Point Ender", 3: "Stroke Type", 4: "Placement / Miss Location"}
    st.subheader(prompts.get(ss.step, "Input"))
    
    options = []
    if ss.step == 1:
        if ss.is_player_a_serving: options = ["1st In", "2nd In", "Ace", "Double Fault", "Let"]
        else: options = ["Return In", "Return Out", "Opp. Ace", "Opp. DF", "Let"]
    elif ss.step == 2: options = ["Winner", "Unforced Error", "Forced Error", "Opp. Winner", "Opp. Error"]
    elif ss.step == 3: options = ["Forehand", "Backhand", "Volley", "Overhead"]
    elif ss.step == 4:
        if "Winner" in ss.current_point.get('Point_Ender', ''): options = ["Crosscourt", "Down the line", "Drop Shot"]
        else: options = ["Net", "Wide", "Long"]

    # Render Buttons efficiently
    cols = st.columns(2 if len(options) % 2 == 0 else 3)
    for i, option in enumerate(options):
        with cols[i % len(cols)]:
            st.button(option, on_click=handle_tap, args=(option,), use_container_width=True)

    st.write("")
    
    # Controls
    c1, c2 = st.columns(2)
    if c1.button("↩ UNDO", use_container_width=True): 
        undo()
        st.rerun() # Explicit rerun needed for undo UI update

    if c2.button("END MATCH", type="primary", use_container_width=True):
        if not ss.history:
            nav("Menu")
            st.rerun()
        else:
            ss.confirm_end = True
            st.rerun()

# --- APP ROUTING ---
def main():
    init_state()
    
    if st.session_state.screen == 'Menu': render_menu()
    elif st.session_state.screen == 'Setup': render_setup()
    elif st.session_state.screen == 'Tracker': render_tracker()
    elif st.session_state.screen == 'Stats': render_stats()

if __name__ == "__main__":
    main()
