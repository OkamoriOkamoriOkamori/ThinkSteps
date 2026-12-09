"""ThinkSteps の画面(Streamlit)

使い方(プロジェクトのフォルダで実行する):
streamlit run src/app.py
"""
import os

import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI

from ai_judge import ROOT, STEPS, judge_with_ai

# ステップの英語名を、入力の順番に並べたリスト
STEP_KEYS = list(STEPS)

# 画面に表示する、各ステップの定義(思考フレームワークの言葉に合わせる)
DEFINITIONS = {
    "ideal": "仕事や働き方を通じて実現したい状態",
    "premise": "取り組むうえで変えられない、または今回は変えないと決めた条件",
    "current": "理想と同じ観点から見た、今の状態",
    "problem": "理想と現状の差",
    "cause": "問題を生み出している状況や事実",
    "task": "問題を解くために取り組む方向性",
    "means": "課題に取り組むための具体的な行動",
}

# 最初に表示する、このアプリの考え方
INTRO = """
ThinkSteps は、転職を考え始めたときに、「何を変えたいのか」を自分で整理することをお手伝いするWebアプリです。

転職の悩みは、「何を望んでいるか」「今どうなっているか」「何が原因か」が混ざったまま考えがちです。

一方で、仕事で問題を解決する時には、目標とする「あるべき姿」と「現状」を比べ、その差（ギャップ）を「問題」として捉える考え方がよく使われます。そして、問題を生み出している原因を踏まえて、解決するために取り組むことを「課題」として定めます。

ThinkSteps は、この考え方を参考にして、転職の悩みの整理を手伝います。「転職したい」という気持ちも、いったん手段の一つとして置き、何を実現したいのか、今どうなっているのかから、順番に考えてみましょう。

"""

# 2ページ目に表示する、ステップで考える方法の説明
GUIDE = """
ThinkSteps では、理想から手段まで、7つのステップを順番に書いていきます。

あなたが書いた内容を、AIが読み、書いた内容がそのステップに合っているかを確かめ、ずれや自分で気づくための問いを返します。

AI は答えや助言を出しません。

AIと一緒に、順番に考えていきましょう。

※ 入力した内容は、判定のために外部の AI サービスに送られます。名前など、個人が分かる情報は書かないでください。
"""

# 公的な相談窓口の一覧(画面上部の欄と、深刻な内容の時のメッセージで使う)
# 相談窓口は　 2026-12-06 に公式サイトで確認
CONSULTATION = """
- **こころの健康相談統一ダイヤル** 0570-064-556(電話をかけた地域の公的な相談窓口につながります。受付時間は地域によって異なり、通話料がかかります)
- **働く人の「こころの耳」(厚生労働省)** 電話 0120-565-455(平日17時〜22時、土日10時〜16時。祝日・年末年始を除く)のほか、SNSやメールでも相談できます。 https://kokoro.mhlw.go.jp/soudan/
- **総合労働相談コーナー(都道府県労働局など)** 職場のいじめ・嫌がらせなど、働くうえでのトラブルを相談できます。 https://www.mhlw.go.jp/general/seido/chihou/kaiketu/soudan.html
- **まもろうよ こころ(厚生労働省)** 電話やSNSで相談できる、ほかの窓口も紹介しています。 https://www.mhlw.go.jp/mamorouyokokoro/

命に危険が迫っているときは、119番に電話してください。
"""

# 深刻な内容の時に表示する、固定のメッセージ
SAFETY_MESSAGE = """
書いてくださった内容から、今とてもつらい状況にあるのかもしれないと感じました。このアプリでの整理は、ここでいったん止めます。

一人で抱え込まず、信頼できる人や、専門の相談窓口に相談してください。
""" + CONSULTATION

load_dotenv(ROOT / ".env") # 手元では、.envを読む(公開先では .env がないので何もしない)
MODEL = os.environ["OPENAI_MODEL"]


@st.cache_resource
def get_client():
    """OpenAI のクライアントを1つだけ作り、使い回す"""
    return OpenAI()


def init_state():
    """最初の1回だけ、画面の状態を用意する"""
    if "page" in st.session_state:
        return
    st.session_state.page = "intro" # 今の画面("intro": 考え方、 "guide": ステップの説明、 "input": 入力)
    st.session_state.current = 0 # 入力できるステップの番号(0~6。7は全部書き終えた状態)
    st.session_state.results = {} # ステップ → AIの判定結果
    st.session_state.judged_text = {} # ステップ → 判定した時の入力
    st.session_state.contexts = {} # ステップ → 判定した時の、前のステップの入力


def get_text(step):
    """ステップの入力欄の、今の文を返す(前後の空白は除く)"""
    return st.session_state.get(f"input_{step}", "").strip()


def earlier_inputs(i):
    """i番目より前のステップの入力を、辞書で返す"""
    return {key: get_text(key) for key in STEP_KEYS[:i]}


def unlock(i):
    """i番目のステップを終え、次のステップの入力欄を出す"""
    st.session_state.current = max(st.session_state.current, i + 1)


def check(i, step):
    """「AIに見てもらう」を押した時に、AIに判定させて結果を保存する"""
    text = get_text(step)
    if not text:
        if step == "premise": # 前提・制約だけは、空欄のまま進める
            st.session_state.results[step] = {"label": "skipped", "good_point": "", "question": ""}
            st.session_state.judged_text[step] = ""
            st.session_state.contexts[step] = earlier_inputs(i)
            unlock(i)
        else:
            st.warning("入力してから「AIに見てもらう」を押してください。")
        return
    
    with st.spinner("AIが読んでいます…"):
        try:
            result = judge_with_ai(get_client(), MODEL, step, earlier_inputs(i), text)
        except Exception:
            st.error("AIに見てもらえませんでした。少し時間をおいて、もう一度「AIに見てもらう」を押してください。")
            return
        
    st.session_state.results[step] = result
    st.session_state.judged_text[step] = text
    st.session_state.contexts[step] = earlier_inputs(i)
    if result["label"] == "ok":
        unlock(i)


def show_result(i, step):
    """判定の結果を表示する。深刻な内容のときはFalseを返す"""
    result = st.session_state.results.get(step)
    # まだ判定していない、または判定のあとで入力を書き換えた場合は何も表示しない
    if result is None or st.session_state.judged_text.get(step) != get_text(step):
        return True
    
    if result["label"] == "safety_concern":
        st.warning(SAFETY_MESSAGE)
        return False
    
    if st.session_state.contexts.get(step) != earlier_inputs(i):
        st.caption("前のステップの内容が変わりました。もう一度「AIに見てもらう」を押すと、今の内容で確認できます。")

    if result["label"] == "skipped":
        st.caption("前提・制約はなしで進みます。")
        return True
    if result["good_point"]:
        st.success(f"**良いところ**\n\n{result['good_point']}")
    if result["label"] == "ok":
        return True

    st.info(f"**AIからの問い**\n\n{result['question']}")
    st.caption("書き直す場合は、上の欄を直して、もう一度「AIに見てもらう」を押してください。") 
    if i == st.session_state.current:
        if st.button("このまま次へ進む", key=f"next_{step}"):
            unlock(i)
            st.rerun()
    return True


def render_step(i, step):
    """1つのステップの見出し、定義、入力欄、ボタン、結果を表示する"""
    st.subheader(f"{i + 1}. {STEPS[step]}")
    st.caption(DEFINITIONS[step])
    if step == "premise":
        st.caption("なければ、空欄のまま「AIに見てもらう」を押すと、次へ進めます。")
    st.text_area(STEPS[step], key=f"input_{step}", label_visibility="collapsed")
    if st.button("AIに見てもらう", key=f"check_{step}"):
        check(i, step)
    return show_result(i, step)

def show_steps():
    """7つのステップの名前と定義を、順番に表示する"""
    for i, step in enumerate(STEP_KEYS):
        st.markdown(f"**{i + 1}. {STEPS[step]}**: {DEFINITIONS[step]}")


def go_to(page):
    """画面を切り替えて、すぐに実行し直す"""
    st.session_state.page = page
    st.rerun()

def show_summary():
    """7つのステップを書き終えた時に、入力をまとめて表示する"""
    st.divider()
    st.subheader("書き終えた内容")
    st.markdown("7つのステップで整理した内容です。理想から手段まで、上から順に読んで、繋がっているかを見直してみてください。")
    lines = []
    for step in STEP_KEYS:
        text = get_text(step) or "(なし)"
        st.markdown(f"**{STEPS[step]}**: {text}")
        lines.append(f"{STEPS[step]}: {text}")
    st.download_button("テキストで保存する", "\n".join(lines), file_name="thinksteps.txt", mime="text/plain")


st.set_page_config(page_title="ThinkSteps", page_icon="💭")
init_state()
st.title("ThinkSteps💭")

if st.session_state.page == "intro":
    st.markdown(INTRO)
    if st.button("次へ", type="primary"):
        go_to("guide")
    st.stop()

if st.session_state.page == "guide":
    st.markdown(GUIDE)
    show_steps()
    if st.button("はじめる", type="primary"):
        go_to("input")
    if st.button("戻る"):
        go_to("intro")
    st.stop()

with st.expander("このアプリの考え方"):
    st.markdown(INTRO)
    st.markdown(GUIDE)
    show_steps()

with st.expander("つらいときの相談窓口"):
    st.markdown(CONSULTATION)

for i, step in enumerate(STEP_KEYS):
    if i > st.session_state.current:
        break
    if not render_step(i, step):
        st.stop()

if st.session_state.current >= len(STEP_KEYS):
    show_summary()