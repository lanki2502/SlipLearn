import cv2
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from datetime import datetime

from sliplearn.config import load_config
from sliplearn.vision import VisionSystem
from sliplearn.communication import GripperLink
from sliplearn.control import AdaptiveGripController
from sliplearn.object_catalog import APPROVED_OBJECTS, check_object

st.set_page_config(page_title="SlipLearn | Robotics Control Centre", page_icon="🤖", layout="wide")

st.markdown("""
<style>
.stApp{background:#0D1725;color:#F3F6FA}
[data-testid="stHeader"]{background:#0D1725}
.block-container{max-width:1800px;padding-top:1rem}
[data-testid="stSidebar"]{background:#111D2C;border-right:1px solid #2A3B50}
[data-testid="stSidebar"] *{color:#E7EDF5}
h1,h2,h3,h4,p,label{color:#F3F6FA}
[data-testid="stMetric"]{background:#172638;border:1px solid #2B4057;padding:13px;border-radius:12px}
[data-testid="stMetricLabel"]{color:#A9B8C9!important}
[data-testid="stMetricValue"]{color:#F4F7FB!important}
[data-testid="stVerticalBlockBorderWrapper"]{background:#152438;border:1px solid #2B4057;border-radius:13px}
.stButton>button{background:#147D7A;color:white;border:1px solid #249D98;border-radius:8px;font-weight:650}
.stButton>button:hover{background:#19948E;color:white}
hr{border-color:#2B4057}
</style>
""", unsafe_allow_html=True)

cfg=load_config()
OBJECT_NAMES=list(APPROVED_OBJECTS.keys())
for key,value in {
    "vision":None,"link":None,"controller":None,"camera_running":False,
    "detections":[],"activity":[],"grip_target":20,"force_history":[]
}.items():
    if key not in st.session_state: st.session_state[key]=value
if st.session_state.vision is None: st.session_state.vision=VisionSystem(cfg.get("camera_index",0))
if st.session_state.link is None:
    st.session_state.link=GripperLink(cfg.get("serial_port","AUTO"),cfg.get("baud_rate",115200),cfg.get("simulation_mode",True))
if st.session_state.controller is None:
    st.session_state.controller=AdaptiveGripController(cfg.get("force_threshold",350),cfg.get("slip_delta_threshold",45),cfg.get("min_grip_pwm",20),cfg.get("max_grip_pwm",90),cfg.get("grip_step",5))

def log_event(message):
    st.session_state.activity.insert(0,{"Time":datetime.now().strftime("%H:%M:%S"),"Event":str(message)})
    st.session_state.activity=st.session_state.activity[:100]

def gauge(value,title,suffix="",maximum=100,color="#20C7B7"):
    fig=go.Figure(go.Indicator(mode="gauge+number",value=max(0,min(float(value),maximum)),
        number={"suffix":suffix,"font":{"size":27,"color":"#F3F6FA"}},
        title={"text":title,"font":{"size":13,"color":"#B7C5D5"}},
        gauge={"axis":{"range":[0,maximum],"tickcolor":"#8292A5"},
        "bar":{"color":color,"thickness":.23},"bgcolor":"#152438","borderwidth":0,
        "steps":[{"range":[0,maximum*.65],"color":"#1C3445"},{"range":[maximum*.65,maximum*.85],"color":"#403B2D"},{"range":[maximum*.85,maximum],"color":"#452E38"}]}))
    fig.update_layout(height=205,margin=dict(l=12,r=12,t=40,b=5),paper_bgcolor="#152438",font_color="#F3F6FA")
    return fig

def title(icon,text,caption=None):
    st.markdown(f"### {icon}  {text}")
    if caption: st.caption(caption)

pages=["Overview Dashboard","Live AI Vision","Object Identification","Gripper Control","Force & Slip Monitoring","Performance Analytics","Object Library","Calibration & Settings"]
with st.sidebar:
    st.markdown("## 🤖 SlipLearn")
    st.caption("AI-BASED AUTONOMOUS ROBOTIC GRIPPER")
    page=st.radio("Navigation",pages,label_visibility="collapsed")
    st.divider()
    st.success("SOFTWARE ONLINE")
    st.warning("SIMULATION MODE · HARDWARE NOT CONNECTED")
    st.caption("Arduino Uno R3 · awaiting connection")
    st.caption("FSR and piezo calibration · pending")

status=st.session_state.link.read_status()
h1,h2,h3=st.columns([2.2,1,1])
with h1:
    st.markdown("# SlipLearn")
    st.caption("AI-Based Autonomous Robotic Gripper · Robotics Control Centre")
with h2: st.metric("Operating mode","SIMULATION")
with h3: st.metric("Camera","LIVE" if st.session_state.camera_running else "STOPPED")
st.divider()

if page=="Overview Dashboard":
    # Fixed-height overview: all panels fit in the initial browser viewport.
    st.markdown("""
    <style>
    .block-container{padding-top:.15rem!important;padding-bottom:.15rem!important;max-width:1900px!important}
    [data-testid="stHeader"]{height:0!important}
    [data-testid="stToolbar"]{height:0!important}
    [data-testid="stMetric"]{padding:4px 7px!important;min-height:0!important}
    [data-testid="stVerticalBlockBorderWrapper"]{padding:0!important}
    [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlock"]{gap:.18rem!important}
    h1{font-size:1.45rem!important;margin:0!important;padding:0!important}
    h2{font-size:1.15rem!important;margin:0!important;padding:0!important}
    h3{font-size:.88rem!important;margin:0 0 .12rem!important;padding:0!important}
    p{margin-bottom:.18rem!important}
    [data-testid="stCaptionContainer"]{font-size:.66rem!important;line-height:1.05!important}
    [data-testid="stPlotlyChart"]{margin:0!important;padding:0!important}
    [data-testid="stPlotlyChart"] iframe{height:112px!important}
    div[data-testid="stButton"] button{min-height:1.7rem!important;padding:.1rem .35rem!important}
    </style>
    """,unsafe_allow_html=True)
    # Minimal title strip; no separate oversized summary row.
    h, a, b, c = st.columns([2.2,1,1,1],vertical_alignment="center")
    with h: st.markdown("# SlipLearn  ·  Robotics Control Centre")
    with a: st.markdown("🟢 **Software online**")
    with b: st.markdown("🟡 **Arduino pending**")
    with c: st.markdown("**SIMULATION MODE**")

    # Row 1: log, camera and grip analysis.
    log_col, vision_col, grip_col = st.columns([1.0,1.55,1.0],gap="small")
    with log_col:
        with st.container(border=True):
            title("▤","Real-Time System Log")
            if st.session_state.activity:
                st.dataframe(pd.DataFrame(st.session_state.activity[:5]),hide_index=True,use_container_width=True,height=112)
            else:
                st.caption("🟢 Software initialised")
                st.caption("🟡 Arduino awaiting connection")
                st.caption("🟡 Sensor calibration pending")
                st.caption("⚪ No grip trials recorded")
    with vision_col:
        with st.container(border=True):
            title("◎","Live AI Vision")
            frame,detections=st.session_state.vision.read() if st.session_state.camera_running else (None,[])
            if frame is not None:
                st.image(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB),use_container_width=True)
                st.session_state.detections=detections
            else:
                st.markdown("<div style=\"height:112px;border:1px dashed #40536B;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#9BAABD;background:#101D2D\">Camera preview · local laptop camera</div>",unsafe_allow_html=True)
            st.caption("Object classification model pending · cloud cannot access laptop webcam")
    with grip_col:
        with st.container(border=True):
            title("◉","Predictive Grip Analysis")
            st.plotly_chart(gauge(st.session_state.grip_target,"Grip command","%",100),use_container_width=True,config={"displayModeBar":False},height=125)
            st.caption("Target force: awaiting calibration")
            st.caption("Slip status: unavailable · Grip: simulation")

    # Row 2: three sensor meters, four servo position indicators and health.
    sensor_col, servo_col, health_col = st.columns([1.15,1.55,1.0],gap="small")
    with sensor_col:
        with st.container(border=True):
            title("⌁","Force & Sensor Status")
            x1,x2,x3=st.columns(3)
            with x1: st.plotly_chart(gauge(0,"FSR 1","%",100,"#20C7B7"),use_container_width=True,config={"displayModeBar":False},height=120)
            with x2: st.plotly_chart(gauge(0,"FSR 2","%",100,"#EBAF4B"),use_container_width=True,config={"displayModeBar":False},height=120)
            with x3: st.plotly_chart(gauge(0,"Piezo","%",100,"#8394A8"),use_container_width=True,config={"displayModeBar":False},height=120)
            st.caption("Sensor meters pending calibration")
    with servo_col:
        with st.container(border=True):
            title("⚙","Servo Position Monitoring")
            ss=st.columns(4)
            for i,col in enumerate(ss,1):
                with col:
                    st.plotly_chart(gauge(0,"S"+str(i),"°",180,"#20C7B7"),use_container_width=True,config={"displayModeBar":False},height=120)
                    st.caption("Pending")
    with health_col:
        with st.container(border=True):
            title("⬡","System Health")
            st.caption("🟢 Python · Online")
            st.caption("🟡 Arduino Uno R3 · Pending")
            st.caption("🟡 Camera · Stopped")
            st.caption("🟡 FSR sensors · Pending")
            st.caption("🟡 Piezo · Pending")
            st.caption("🟡 Safety verification · Pending")

    # Row 3: three compact analytics panels.
    perf_col, trend_col, object_col = st.columns([1.0,1.45,1.15],gap="small")
    with perf_col:
        with st.container(border=True):
            title("▥","Grip Performance Analytics")
            st.metric("Verified grip attempts","0")
            st.caption("Success / failed / slip rates appear after real trials.")
    with trend_col:
        with st.container(border=True):
            title("⌁","Force Trend · Real Time")
            st.markdown("<div style=\"height:88px;border:1px dashed #40536B;border-radius:7px;display:flex;align-items:center;justify-content:center;color:#9BAABD\">Waiting for calibrated FSR samples</div>",unsafe_allow_html=True)
    with object_col:
        with st.container(border=True):
            title("▥","Object-wise Grip Results")
            st.markdown("<div style=\"height:88px;border:1px dashed #40536B;border-radius:7px;display:flex;align-items:center;justify-content:center;color:#9BAABD;text-align:center\">Success-rate graph after verified trials</div>",unsafe_allow_html=True)

elif page=="Live AI Vision":
    title("◎","Live AI Vision","Camera access requires running this app locally on your laptop.")
    a,b=st.columns(2)
    with a:
        if st.button("Start camera",use_container_width=True):
            ok=st.session_state.vision.start()
            st.session_state.camera_running=bool(ok)
            log_event("Camera started" if ok else "Camera could not be opened")
            st.rerun()
    with b:
        if st.button("Stop camera",use_container_width=True):
            st.session_state.vision.stop(); st.session_state.camera_running=False
            log_event("Camera stopped"); st.rerun()
    frame,detections=st.session_state.vision.read() if st.session_state.camera_running else (None,[])
    if frame is not None:
        st.image(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB),use_container_width=True)
        st.session_state.detections=detections
        st.dataframe(pd.DataFrame(detections),use_container_width=True,hide_index=True)
    else: st.info("No camera frame available.")
    st.caption("Current OpenCV module finds contours. It does not yet recognise bottle/cup/book classes.")

elif page=="Object Identification":
    title("◇","Object Identification","Manual catalogue verification until trained object recognition is integrated.")
    if st.session_state.detections: st.dataframe(pd.DataFrame(st.session_state.detections),use_container_width=True,hide_index=True)
    else: st.info("No visual candidates. Start the local camera first.")
    obj=st.selectbox("Catalogue class for manual verification",OBJECT_NAMES)
    weight=st.number_input("Measured object weight (g)",min_value=0.0,max_value=500.0,value=10.0)
    if st.button("Validate selected object"):
        ok,msg=check_object(obj,weight)
        (st.success if ok else st.error)(msg); log_event(f"Object validation: {obj} — {msg}")

elif page=="Gripper Control":
    title("⚙","Gripper Control","Software simulation only. Physical servo actuation is disabled.")
    st.warning("Do not enable hardware actuation until firmware, servo limits, external power, sensor calibration and emergency stop are tested.")
    obj=st.selectbox("Approved object",OBJECT_NAMES)
    weight=st.number_input("Measured object weight (g)",min_value=0.0,max_value=500.0,value=10.0)
    ok,msg=check_object(obj,weight)
    (st.success if ok else st.error)(msg)
    target=st.slider("Grip command (%)",0,100,int(st.session_state.grip_target))
    st.progress(target/100)
    a,b=st.columns(2)
    with a:
        if st.button("Apply simulated grip",disabled=not ok,use_container_width=True):
            st.session_state.link.send_grip(target); st.session_state.grip_target=target
            log_event(f"Simulation grip command {target}%"); st.success("Simulation command recorded.")
    with b:
        if st.button("Simulated release",use_container_width=True):
            st.session_state.link.release(); st.session_state.grip_target=0
            log_event("Simulation release"); st.success("Simulation release recorded.")
    force=st.number_input("Test force index (simulation)",min_value=0.0,max_value=1000.0,value=100.0)
    if st.button("Run adaptive controller test"):
        new,msg=st.session_state.controller.update(force); st.session_state.grip_target=new
        log_event(msg); st.info(f"{msg} · Suggested command {new}%")
    st.caption("The test input is simulated, not an FSR sensor measurement.")

elif page=="Force & Slip Monitoring":
    title("⌁","Force & Slip Monitoring","Live sensor meters and plots will activate after Arduino integration and calibration.")
    a,b=st.columns(2)
    with a: st.plotly_chart(gauge(0,"FSR 1 · not connected","%"),use_container_width=True,config={"displayModeBar":False})
    with b: st.plotly_chart(gauge(0,"FSR 2 · not connected","%",100,"#EBAF4B"),use_container_width=True,config={"displayModeBar":False})
    st.warning("Placeholder gauges are not zero-force readings.")
    st.metric("Piezo vibration","Not connected")
    st.metric("Slip status","Unavailable until calibration")

elif page=="Performance Analytics":
    title("▥","Performance Analytics","Charts use recorded software events; verified grip success requires hardware trials.")
    events=pd.DataFrame(st.session_state.activity)
    a,b,c=st.columns(3)
    a.metric("Recorded events",len(events)); b.metric("Visual candidates",len(st.session_state.detections)); c.metric("Verified grip successes","Not measured")
    if not events.empty:
        counts=events["Event"].value_counts().rename_axis("Event").reset_index(name="Count")
        fig=go.Figure(go.Bar(x=counts["Event"],y=counts["Count"],marker_color="#20B99A"))
        fig.update_layout(title="Recorded event counts",paper_bgcolor="#152438",plot_bgcolor="#152438",font_color="#EAF0F7",height=350)
        st.plotly_chart(fig,use_container_width=True)
        st.dataframe(events,use_container_width=True,hide_index=True)
    else: st.info("Analytics graphs populate as software tests and events are recorded.")

elif page=="Object Library":
    title("◇","Approved Object Library","Configured categories and provisional weight limits.")
    rows=[{"Object":v.get("display_name",k),"Class key":k,"Maximum weight (g)":v.get("max_weight_g","Not specified")} for k,v in APPROVED_OBJECTS.items()]
    st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
    st.caption("Catalogue entries do not mean the camera currently recognises these classes.")

elif page=="Calibration & Settings":
    title("⚙","Calibration & Settings","Hardware settings are provisional until physical components are checked.")
    st.json(cfg)
    st.subheader("Planned Arduino Uno R3 pin map")
    st.dataframe(pd.DataFrame([
        ["Servo 1 signal","D3"],["Servo 2 signal","D5"],["Servo 3 signal","D6"],["Servo 4 signal","D9"],
        ["FSR 1 divider output","A0"],["FSR 2 divider output","A1"],["Piezo module output","A2"]
    ],columns=["Component","Planned pin"]),use_container_width=True,hide_index=True)
    st.warning("Verify pin assignments, sensor labels, servo power supply and common ground before applying power.")
    st.subheader("Commissioning checklist")
    for i,label in enumerate(["Confirm Arduino Uno R3 and USB serial port","Verify regulated external 5V servo supply and common ground","Calibrate FSR 1 and FSR 2 against known loads","Calibrate piezo vibration baseline","Set safe mechanical limits for all four servos","Verify emergency stop before enabling actuation"]):
        st.checkbox(label,key=f"commission_{i}")

st.divider()
st.caption("SLIPLEARN · AI-Based Autonomous Robotic Gripper · Simulation dashboard until hardware commissioning.")
