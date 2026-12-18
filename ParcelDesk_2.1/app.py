import json
import sqlite3
import uuid
from urllib.request import urlopen
import pandas as pd
import streamlit as st
from agent import ROOT
from planner import run, choose
from verified import verified
from evaluate import evaluate, save, demo, replay

st.set_page_config(page_title="ParcelDesk",page_icon="📦",layout="wide")
st.markdown("""<style>
.block-container{max-width:1120px;padding-top:3rem}
[data-testid="stMetric"]{padding:16px;border:1px solid #d7e2e5;border-radius:14px}
h1,h2,h3{letter-spacing:-.035em}
</style>""",unsafe_allow_html=True)
s=st.session_state
st.sidebar.title("📦 ParcelDesk")
page=st.sidebar.radio("Workspace",["Support desk","Evaluation","Review tickets"])
st.sidebar.divider()
engine=st.sidebar.selectbox("Decision engine",["Offline demo","Ollama","Replay fault"])
model=st.sidebar.text_input("Local model","qwen3:4b") if engine=="Ollama" else ""
mode=st.sidebar.radio("Planner",["Verified","Original"])
st.sidebar.caption({"Offline demo":"Rule-based simulation. No model required.",
                    "Replay fault":"Simulates an unnecessary policy lookup after a return.",
                    "Ollama":"Live decisions from your local model."}[engine])
db=ROOT/"tickets.sqlite"


def ready():
    try:
        with urlopen("http://127.0.0.1:11434/api/tags",timeout=3) as res:
            if model in [x["name"] for x in json.load(res)["models"]]:
                return True
    except (OSError,ValueError,KeyError):
        pass
    st.error("Start Ollama and install the selected model. For the default, run ollama pull qwen3:4b.")
    return False


def show(role,msg,trace):
    with st.chat_message(role):
        st.write(msg)
        if trace:
            with st.expander("Decision trace"):
                st.code("\n".join(trace),language=None,wrap_lines=True)


if page=="Support desk":
    st.title("Support desk")
    st.caption(f"{mode} planner  ·  {model or engine}  ·  Sample orders only")
    if st.sidebar.button("New conversation") or s.get("config")!=(engine,mode,model):
        s.config=(engine,mode,model)
        s.case=uuid.uuid4().hex
        s.dialogue={}
        s.messages=[]
    with st.expander("Order reference  ·  4 sample orders"):
        st.dataframe(pd.read_csv(ROOT/"orders.csv").astype("string").fillna("—"),hide_index=True)
        st.caption("RET-01 allows unopened items up to 30 days after delivery.")
    for entry in s.messages:
        show(*entry)
    suggestion=None
    if not s.messages:
        st.subheader("How can I help?")
        for col,q in zip(st.columns(3),["Track order 1002","Return order 1001","I need a human"]):
            if col.button(q,use_container_width=True):
                suggestion=q
    if s.messages and s.dialogue.get("asked_condition"):
        st.caption("Try “no” to confirm the item is unopened, or “Track order 9999” to switch tasks.")
    message=st.chat_input("Ask about tracking, returns or a support ticket") or suggestion
    if message and (engine!="Ollama" or ready()):
        with st.spinner("Checking the order…"):
            handler=verified if mode=="Verified" else run
            decision={"Ollama":choose,"Offline demo":demo,"Replay fault":replay}[engine]
            reply,trace=handler(message,s.dialogue,s.case,db,model,decision)
            if engine!="Ollama":
                trace=[t.replace("Model selected","Simulator selected") for t in trace]
            s.messages.extend([("user",message,[]),("assistant",reply,trace)])
        st.rerun()
elif page=="Review tickets":
    st.title("Review tickets")
    st.caption("Local SQLite records only. No messages are sent to customer service.")
    if db.exists():
        with sqlite3.connect(db) as conn:
            for number,issue in conn.execute("SELECT id,issue FROM tickets ORDER BY id DESC"):
                with st.container(border=True):
                    st.markdown(f"**Ticket #{number}**")
                    st.text(issue)
    else:
        st.info("No tickets yet. Ask for a human in the support desk.")
else:
    st.title("Evaluation")
    st.caption("50 scenarios  /  6 categories  /  both planners")
    live=engine=="Ollama"
    st.info("Live comparison uses your local model and may take several minutes." if live else
            "Scripted comparison with deliberate stale-context errors. These scores do not measure Qwen accuracy.")
    repeats=st.selectbox("Trials per scenario",[1,2,3]) if live else 1
    if st.button("Run live comparison" if live else "Run scripted comparison",type="primary"):
        if not live or ready():
            bar=st.progress(0)
            save(evaluate(model,repeats,bar.progress))
            s.pop("report",None)
    files=sorted((ROOT/"results").glob("*.csv"),key=lambda f:f.stat().st_mtime,reverse=True)
    if not files:
        st.stop()
    path=st.selectbox("Saved run",files,format_func=lambda f:f.stem,key="report")
    df=pd.read_csv(path,keep_default_na=False)
    st.subheader(df.engine.iloc[0])
    scores=df.groupby("planner").passed.mean()*100
    a,b,c=st.columns(3)
    a.metric("Original",f"{scores.Original:.1f}%")
    b.metric("Verified",f"{scores.Verified:.1f}%")
    c.metric("Change",f"{scores.Verified-scores.Original:+.1f} pp")
    st.subheader("Pass rate by category (%)")
    st.bar_chart(df.groupby(["group","planner"]).passed.mean().unstack()*100,stack=False,color=["#7689ac","#008674"])
    st.caption("A scenario passes when all turns match the expected response and policy use. Timing covers the entire conversation.")
    st.download_button("Download results and traces",path.read_bytes(),path.name,"text/csv")
    subset=df[~df.passed] if st.checkbox("Failures only",value=True) else df
    st.dataframe(subset[["scenario","trial","planner","group","passed","seconds","errors"]],hide_index=True)
    if len(subset):
        idx=st.selectbox("Inspect conversation",list(subset.index),format_func=lambda i:
                         f"#{df.scenario[i]} · {df.planner[i]} · Trial {df.trial[i]}")
        for turn in json.loads(df.log[idx]):
            show("user",turn["message"],[])
            show("assistant",turn["reply"],turn["trace"])
