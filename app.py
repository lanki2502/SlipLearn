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

def gauge(value,title,suffix="",maximum=100,color="#20C7B7",height=205):
    fig=go.Figure(go.Indicator(mode="gauge+number",value=max(0,min(float(value),maximum)),
        number={"suffix":suffix,"font":{"size":27,"color":"#F3F6FA"}},
        title={"text":title,"font":{"size":13,"color":"#B7C5D5"}},
        gauge={"axis":{"range":[0,maximum],"tickcolor":"#8292A5"},
        "bar":{"color":color,"thickness":.23},"bgcolor":"#152438","borderwidth":0,
        "steps":[{"range":[0,maximum*.65],"color":"#1C3445"},{"range":[maximum*.65,maximum*.85],"color":"#403B2D"},{"range":[maximum*.85,maximum],"color":"#452E38"}]}))
    fig.update_layout(height=height,margin=dict(l=5,r=5,t=30,b=2),paper_bgcolor="#172638",plot_bgcolor="#172638",font_color="#F3F6FA")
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
if page!="Overview Dashboard":
    h1,h2,h3=st.columns([2.2,1,1])
    with h1:
        st.markdown("# SlipLearn")
        st.caption("AI-Based Autonomous Robotic Gripper · Robotics Control Centre")
    with h2: st.metric("Operating mode","SIMULATION")
    with h3: st.metric("Camera","LIVE" if st.session_state.camera_running else "STOPPED")
    st.divider()

if page=="Overview Dashboard":
    # Pixel-proportioned dashboard based on the user's 1672 x 941 reference.
    st.markdown("""
    <style>
    .stApp{background:#0B1522!important;color:#F2F6FA!important}
    [data-testid="stHeader"],[data-testid="stToolbar"],footer{display:none!important}
    .block-container{width:100%!important;max-width:none!important;padding:0 10px 4px 10px!important}
    [data-testid="stSidebar"]{width:242px!important;min-width:242px!important;max-width:242px!important;background:#101C2A!important;border-right:1px solid #26394D!important}
    [data-testid="stSidebar"]>div{width:242px!important}
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.45rem!important}
    [data-testid="stSidebar"] h2{font-size:1.45rem!important;margin:20px 0 6px!important}
    [data-testid="stSidebar"] [role="radiogroup"]{gap:7px!important}
    [data-testid="stSidebar"] label{font-size:.91rem!important;padding:5px 4px!important}
    [data-testid="stSidebar"] [data-testid="stAlert"]{padding:8px 10px!important}
    [data-testid="stVerticalBlockBorderWrapper"]{background:#192A3B!important;border:1px solid #30465B!important;border-radius:12px!important;padding:0!important}
    [data-testid="stVerticalBlockBorderWrapper"]>div{padding:8px 10px!important}
    [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlock"]{gap:3px!important}
    h1{font-size:1.8rem!important;line-height:1.1!important;margin:0!important;padding:0!important}
    h2{font-size:1.12rem!important;line-height:1.2!important;margin:0!important;padding:0!important}
    h3{font-size:1.02rem!important;line-height:1.15!important;margin:0 0 5px!important;padding:0!important}
    p{margin:0 0 3px!important}
    [data-testid="stCaptionContainer"]{font-size:.68rem!important;line-height:1.1!important}
    [data-testid="stPlotlyChart"]{margin:0!important;padding:0!important}
    [data-testid="stPlotlyChart"] iframe{border:0!important}
    [data-testid="stDataFrame"]{font-size:.72rem!important}
    </style>
    """,unsafe_allow_html=True)

    # One slim top bar, matching the reference's 72 px header.
    brand,sub,arduino,camera,mode=st.columns([1.05,2.05,1.05,.9,1.1],vertical_alignment="center")
    with brand: st.markdown("## 🤖 SlipLearn")
    with sub: st.markdown("**AI-Based Autonomous Robotic Gripper**")
    with arduino: st.markdown("🟡 Arduino Pending")
    with camera: st.markdown("🟡 Camera Stopped")
    with mode: st.markdown("**Operating Mode: Simulation**")
    st.markdown("<div style='height:1px;background:#26394D;margin:4px 0 8px'></div>",unsafe_allow_html=True)

    # First row: 318 px visual hierarchy — log, central camera, predictive grip.
    log_col,vision_col,grip_col=st.columns([1.05,1.65,1.05],gap="small")
    with log_col:
        with st.container(border=True):
            title("▤","Real-Time System Log")
            if st.session_state.activity:
                st.dataframe(pd.DataFrame(st.session_state.activity[:6]),hide_index=True,use_container_width=True,height=205)
            else:
                st.markdown("<div style='height:225px;line-height:2.15;color:#D9E3ED'>🟢 &nbsp;Software initialised<br>🟡 &nbsp;Arduino awaiting connection<br>🟡 &nbsp;Sensor calibration pending<br>⚪ &nbsp;No grip trials recorded</div>",unsafe_allow_html=True)
    with vision_col:
        with st.container(border=True):
            title("▣","Live AI Vision")
            frame,detections=st.session_state.vision.read() if st.session_state.camera_running else (None,[])
            if frame is not None:
                st.image(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB),use_container_width=True)
                st.session_state.detections=detections
            else:
                st.markdown("<div style='height:246px;background:#101C2A;border-radius:8px;border:1px solid #293D51;display:flex;align-items:center;justify-content:center;color:#91A2B5'>Live camera preview · waiting for local camera</div>",unsafe_allow_html=True)
            st.caption("Object recognition will appear when the camera and trained model are available.")
    with grip_col:
        with st.container(border=True):
            title("◉","Predictive Grip Analysis")
            st.plotly_chart(gauge(st.session_state.grip_target,"Grip Command","%",100,"#20CFA4",220),use_container_width=True,config={"displayModeBar":False})
            st.caption("Target force · Awaiting calibration")
            st.caption("Slip probability · Not measured")
            st.caption("Grip status · Simulation")

    # Second row: three sensor gauges, four servo gauges, system-health list.
    force_col,servo_col,health_col=st.columns([1.25,1.55,.95],gap="small")
    with force_col:
        with st.container(border=True):
            title("⌁","Force & Sensor Status")
            cols=st.columns(3)
            for col,label,colr in zip(cols,["FSR 1","FSR 2","Vibration"],["#20CFA4","#F2B943","#8496A9"]):
                with col:
                    st.plotly_chart(gauge(0,label,"%",100,colr,150),use_container_width=True,config={"displayModeBar":False})
            st.caption("Sensor values pending calibration")
    with servo_col:
        with st.container(border=True):
            title("⚙","Servo Position Monitoring")
            cols=st.columns(4)
            names=["S1 (Base)","S2 (Shoulder)","S3 (Elbow)","S4 (Gripper)"]
            for col,label in zip(cols,names):
                with col:
                    st.plotly_chart(gauge(0,label,"°",180,"#20C7B7",150),use_container_width=True,config={"displayModeBar":False})
    with health_col:
        with st.container(border=True):
            title("⬡","System Health")
            for line in ["🟡 Arduino Uno R3 · Pending","🟡 Camera · Stopped","🟡 Power (5V) · Not monitored","🟡 Safety status · Pending"]:
                st.markdown("<div style='background:#203247;border:1px solid #30465B;border-radius:8px;padding:7px 8px;margin:4px 0;font-size:12px'>"+line+"</div>",unsafe_allow_html=True)

    # Third row: analytics cards at matching widths and heights.
    perf_col,trend_col,object_col=st.columns([1.05,1.25,1.1],gap="small")
    with perf_col:
        with st.container(border=True):
            title("▥","Grip Performance Analytics")
            fig=go.Figure(go.Pie(values=[1],labels=["No trials yet"],hole=.68,marker_colors=["#35495B"],textinfo="none",sort=False))
            fig.update_layout(height=185,showlegend=False,margin=dict(l=0,r=0,t=0,b=0),paper_bgcolor="#192A3B",annotations=[dict(text="0<br><span style='font-size:12px'>Attempts</span>",x=.5,y=.5,showarrow=False,font=dict(size=23,color="#F2F6FA"))])
            st.plotly_chart(fig,use_container_width=True,config={"displayModeBar":False})
            st.caption("Successful · Failed · Slip detected — awaiting verified trials")
    with trend_col:
        with st.container(border=True):
            title("⌁","Force Trend (Real-Time)")
            fig=go.Figure()
            fig.update_layout(height=205,margin=dict(l=35,r=10,t=5,b=25),paper_bgcolor="#192A3B",plot_bgcolor="#152638",font_color="#DCE6F0",xaxis=dict(title="Time (s)",range=[0,30],gridcolor="#2B4054"),yaxis=dict(title="Force (N)",range=[0,1],gridcolor="#2B4054"),showlegend=False)
            st.plotly_chart(fig,use_container_width=True,config={"displayModeBar":False})
            st.caption("Waiting for calibrated FSR 1 and FSR 2 samples")
    with object_col:
        with st.container(border=True):
            title("▥","Object-wise Grip Results")
            fig=go.Figure()
            fig.update_layout(height=205,margin=dict(l=35,r=8,t=5,b=30),paper_bgcolor="#192A3B",plot_bgcolor="#152638",font_color="#DCE6F0",xaxis=dict(title="Object",gridcolor="#2B4054"),yaxis=dict(title="Success Rate (%)",range=[0,100],gridcolor="#2B4054"),showlegend=False)
            st.plotly_chart(fig,use_container_width=True,config={"displayModeBar":False})
            st.caption("Results populate after real grip trials")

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
