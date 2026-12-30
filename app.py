try:
    import cv2
except Exception:
    cv2 = None
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import av
from streamlit_webrtc import VideoProcessorBase, webrtc_streamer
from datetime import datetime

from sliplearn.config import load_config
from sliplearn.vision import VisionSystem
from sliplearn.communication import GripperLink
from sliplearn.control import AdaptiveGripController
from sliplearn.object_catalog import APPROVED_OBJECTS, check_object

st.set_page_config(page_title="SlipLearn | Robotics Control Centre", page_icon="🤖", layout="wide", initial_sidebar_state="expanded")

class BrowserCameraProcessor(VideoProcessorBase):
    """Runs YOLO object detection on frames sent securely by the browser."""
    def __init__(self):
        self.latest_detections = []
        self.frame_count = 0
        self.vision = VisionSystem(camera_index=0)
        self.last_detections = []

    def recv(self, frame):
        image = frame.to_ndarray(format="bgr24")
        if cv2 is None:
            self.latest_detections = []
            return frame
        image = cv2.resize(image, (640, 360), interpolation=cv2.INTER_AREA)
        self.frame_count += 1
        # Infer every third frame to keep the browser preview responsive.
        if self.frame_count == 1 or self.frame_count % 3 == 0:
            self.last_detections = self.vision.detect_frame(image)
        else:
            for item in self.last_detections:
                x, y, w, h = item["bbox"]
                cv2.rectangle(image, (x, y), (x+w, y+h), (0, 220, 80), 2)
                confidence = item.get("confidence")
                label = item["label"]
                overlay = f"{label} {confidence:.0%}" if confidence is not None else label
                cv2.putText(image, overlay, (x, max(20, y-8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 80), 2)
        self.latest_detections = list(self.last_detections)
        return av.VideoFrame.from_ndarray(image, format="bgr24")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
.stApp{background:linear-gradient(135deg,#081321 0%,#0D1B2B 55%,#101F30 100%)!important;color:#F4F7FB!important;font-family:'Inter','Segoe UI',sans-serif!important}
.stApp p,.stApp label,.stApp div{font-family:'Inter','Segoe UI',sans-serif}
[data-testid="stHeader"]{background:#0B1725}
.block-container{max-width:1800px;padding-top:.7rem}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#101E2D 0%,#0B1724 100%)!important;border-right:1px solid #29445A!important;box-shadow:5px 0 22px rgba(0,0,0,.16)}
[data-testid="stSidebar"] *{color:#EAF2FA}
h1,h2,h3,h4,p,label{color:#F4F7FB}
[data-testid="stMetric"]{background:linear-gradient(145deg,#1B3044,#152639)!important;border:1px solid #35516A!important;padding:13px;border-radius:12px;box-shadow:0 5px 18px rgba(0,0,0,.12)}
[data-testid="stMetricLabel"]{color:#AFC2D4!important}
[data-testid="stMetricValue"]{color:#F7FAFD!important}
[data-testid="stVerticalBlockBorderWrapper"]{background:linear-gradient(145deg,#1B2D40,#142438)!important;border:1px solid #35516A!important;border-radius:13px;box-shadow:0 5px 18px rgba(0,0,0,.12)}
.stButton>button{background:linear-gradient(135deg,#087F83,#12A69B)!important;color:white!important;border:1px solid #35C9B9!important;border-radius:9px;font-weight:700;letter-spacing:.1px}
.stButton>button:hover{background:linear-gradient(135deg,#0B9998,#20BFAE)!important;color:white!important}
hr{border-color:#30485D!important}
/* Readable type scale and high-contrast status banners */
.stApp{font-size:16px!important}
.stApp p,.stApp li,.stApp label,.stApp [data-testid="stCaptionContainer"]{font-size:15px!important;line-height:1.45!important}
.stApp h1{font-size:2rem!important;font-weight:800!important;letter-spacing:-.6px!important}
.stApp h2{font-size:1.5rem!important;font-weight:750!important}
.stApp h3{font-size:1.15rem!important;font-weight:700!important}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{font-size:14px!important}
[data-testid="stSidebar"] [role="radiogroup"] label{font-size:15px!important;font-weight:600!important;padding:7px 8px!important}
[data-testid="stAlert"]{border-radius:10px!important;border:1px solid #38536B!important;box-shadow:none!important}
[data-testid="stAlert"][kind="success"],[data-testid="stAlert"]:has(svg[aria-label="Success"]){background:#12392F!important;color:#C8F7E4!important}
[data-testid="stAlert"][kind="warning"],[data-testid="stAlert"]:has(svg[aria-label="Warning"]){background:#3A2D18!important;color:#FFE5A8!important}
[data-testid="stAlert"] p,[data-testid="stAlert"] div{color:inherit!important;font-size:13px!important;font-weight:650!important}
[data-testid="stCaptionContainer"]{color:#AFC2D4!important}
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
        title={"text":title,"font":{"size":11,"color":"#B7C5D5"}},
        gauge={"axis":{"range":[0,maximum],"tickcolor":"#8292A5","tickfont":{"size":8,"color":"#9FB0C2"},"nticks":3},
        "bar":{"color":color,"thickness":.23},"bgcolor":"#152438","borderwidth":0,
        "steps":[{"range":[0,maximum*.65],"color":"#1C3445"},{"range":[maximum*.65,maximum*.85],"color":"#403B2D"},{"range":[maximum*.85,maximum],"color":"#452E38"}]}))
    fig.update_layout(height=height,margin=dict(l=4,r=4,t=38,b=10),paper_bgcolor="#192A3B",plot_bgcolor="#192A3B",font_color="#F3F6FA")
    return fig

def title(icon,text,caption=None):
    st.markdown(f"### <span style='color:#35D6C5;font-size:1.05em;margin-right:7px'>{icon}</span> {text}",unsafe_allow_html=True)
    if caption: st.caption(caption)

pages=["Overview Dashboard","Live AI Vision","Object Identification","Gripper Control","Force & Slip Monitoring","Performance Analytics","Object Library","Calibration & Settings"]
with st.sidebar:
    st.markdown("""
    <div style="display:flex;align-items:center;gap:10px;padding:8px 2px 4px">
      <svg width="48" height="48" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="SlipLearn robotic arm logo">
        <path d="M10 49h13l5-12 9-5 5-13 10-5" stroke="#31D6C4" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M40 19l-7-7m7 7 9 1m-9-1 2 10m2-17 6-5m-6 5-8 1" stroke="#31D6C4" stroke-width="4" stroke-linecap="round"/>
        <circle cx="28" cy="37" r="4" fill="#F2B94B"/><circle cx="42" cy="19" r="4" fill="#31D6C4"/>
        <path d="M7 53h20" stroke="#31D6C4" stroke-width="4" stroke-linecap="round"/>
      </svg>
      <div><div style="font-size:24px;font-weight:800;letter-spacing:-.8px;color:#F5FAFF">SlipLearn</div>
      <div style="font-size:9px;letter-spacing:1.2px;color:#91A9BC;font-weight:600">ROBOTICS CONTROL</div></div>
    </div>
    """,unsafe_allow_html=True)
    page=st.radio("Navigation",pages,label_visibility="collapsed")
    st.divider()
    st.markdown("""
    <div style="background:#12392F;border:1px solid #23866A;border-radius:10px;padding:13px 12px;margin:8px 0 10px;color:#E5FFF5;font-size:15px;font-weight:750;letter-spacing:.3px">
      <span style="color:#43E0A7">●</span>&nbsp; SOFTWARE ONLINE
    </div>
    <div style="background:#3A2D18;border:1px solid #9A7432;border-radius:10px;padding:13px 12px;margin:8px 0 12px;color:#FFF0C8;font-size:14px;font-weight:750;line-height:1.45">
      <span style="color:#FFC85A">●</span>&nbsp; SIMULATION MODE<br>
      <span style="font-size:12px;font-weight:550;color:#EBD8AF">Hardware not connected</span>
    </div>
    <div style="color:#D5E1EC;font-size:14px;line-height:1.55;margin:8px 2px">
      <b style="color:#F5F8FC">Arduino Uno R3</b><br>Awaiting connection
    </div>
    <div style="color:#D5E1EC;font-size:14px;line-height:1.55;margin:8px 2px">
      <b style="color:#F5F8FC">FSR and piezo sensors</b><br>Calibration pending
    </div>
    """,unsafe_allow_html=True)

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
    # Compact, aligned three-row dashboard sized for a 16:9 laptop viewport.
    st.markdown("""
    <style>
    /* Desktop-first dashboard sizing with readable typography */
    .stApp{background:#0B1522!important;color:#F2F6FA!important;font-size:15px!important}
    [data-testid="stHeader"],[data-testid="stToolbar"],footer{display:none!important}
    .block-container{width:100%!important;max-width:1920px!important;padding:8px 18px 10px!important}
    [data-testid="stSidebar"]{display:block!important;visibility:visible!important;width:250px!important;min-width:250px!important;max-width:250px!important;flex:0 0 250px!important;background:#101C2A!important;border-right:1px solid #26394D!important;transform:none!important}
    [data-testid="stSidebar"]>div,[data-testid="stSidebar"] [data-testid="stSidebarContent"]{width:250px!important;min-width:250px!important}
    [data-testid="stSidebar"] [data-testid="stSidebarContent"]{padding:14px 12px!important}
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.5rem!important}
    [data-testid="stSidebar"] label{font-size:14px!important;line-height:1.35!important;font-weight:600!important;padding:6px 5px!important}
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{font-size:14px!important;line-height:1.45!important}
    [data-testid="stSidebar"] [data-testid="stAlert"]{padding:8px 10px!important;margin:4px 0!important}
    [data-testid="stSidebar"] [data-testid="stAlert"] *{font-size:13px!important;line-height:1.4!important}
    [data-testid="stVerticalBlockBorderWrapper"]{background:#192A3B!important;border:1px solid #30465B!important;border-radius:11px!important;min-width:0!important;align-self:flex-start!important}
    [data-testid="stVerticalBlockBorderWrapper"]>div{padding:10px 12px!important}
    [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlock"]{gap:.4rem!important}
    [data-testid="stHorizontalBlock"]{gap:.75rem!important;align-items:flex-start!important}
    [data-testid="column"]{min-width:0!important}
    h1{font-size:1.7rem!important;line-height:1.2!important;font-weight:800!important;margin:0 0 5px!important}
    h2{font-size:1.3rem!important;line-height:1.25!important;font-weight:750!important;margin:0 0 6px!important}
    h3{font-size:1.08rem!important;line-height:1.3!important;font-weight:700!important;margin:0 0 7px!important;white-space:normal!important;overflow-wrap:anywhere!important}
    p,li,[data-testid="stMarkdownContainer"],[data-testid="stCaptionContainer"]{font-size:14px!important;line-height:1.4!important}
    [data-testid="stCaptionContainer"]{color:#AFC2D4!important;margin-top:4px!important;margin-bottom:3px!important}
    [data-testid="stMetricLabel"]{font-size:13px!important}
    [data-testid="stMetricValue"]{font-size:24px!important}
    [data-testid="stPlotlyChart"]{margin:0!important;padding:0!important;min-width:0!important}
    [data-testid="stPlotlyChart"] iframe{max-width:100%!important}
    [data-testid="stDataFrame"]{font-size:13px!important}
    .stButton>button{font-size:14px!important;min-height:38px!important}
    hr{border-color:#30485D!important}
    @media (min-width:1500px){
      .block-container{padding-left:22px!important;padding-right:22px!important}
      h1{font-size:1.8rem!important}
      h3{font-size:1.12rem!important}
      p,li,[data-testid="stCaptionContainer"]{font-size:14.5px!important}
    }
    @media (max-width:1100px){
      .block-container{padding-left:10px!important;padding-right:10px!important}
      [data-testid="stSidebar"]{width:220px!important;min-width:220px!important;max-width:220px!important;flex-basis:220px!important}
      [data-testid="stSidebar"]>div,[data-testid="stSidebar"] [data-testid="stSidebarContent"]{width:220px!important;min-width:220px!important}
      [data-testid="stHorizontalBlock"]{gap:.45rem!important}
      h3{font-size:1rem!important}
    }
    </style>
    """,unsafe_allow_html=True)

    # Header strip: high-contrast status pills inspired by the supplied reference.
    brand,sub,statuses=st.columns([1.0,1.8,2.7],gap="small",vertical_alignment="center")
    with brand:
        st.markdown("### <span style='color:#31D6C4'>◉</span> SlipLearn",unsafe_allow_html=True)
    with sub:
        st.markdown("**AI-Based Autonomous Robotic Gripper**")
    with statuses:
        st.markdown("""
        <div style="display:flex;align-items:center;justify-content:flex-end;gap:10px;flex-wrap:nowrap;padding:5px 0">
          <div style="display:flex;align-items:center;gap:8px;background:#14283A;border:1px solid #36546A;border-radius:999px;padding:9px 13px;white-space:nowrap;color:#F4F8FC;font-size:14px;font-weight:650">
            <span style="width:10px;height:10px;border-radius:50%;background:#F2B94B;box-shadow:0 0 8px #F2B94B"></span> Arduino Pending
          </div>
          <div style="display:flex;align-items:center;gap:8px;background:#14283A;border:1px solid #36546A;border-radius:999px;padding:9px 13px;white-space:nowrap;color:#F4F8FC;font-size:14px;font-weight:650">
            <span style="width:10px;height:10px;border-radius:50%;background:#F2B94B;box-shadow:0 0 8px #F2B94B"></span> Camera Stopped
          </div>
          <div style="display:flex;align-items:center;gap:8px;background:#102B38;border:1px solid #1AAFA7;border-radius:999px;padding:9px 13px;white-space:nowrap;color:#F4F8FC;font-size:14px;font-weight:650">
            <span style="color:#35D6C5;font-size:17px">◈</span> Operating Mode: <span style="color:#35D6C5">Simulation</span>
          </div>
        </div>
        """,unsafe_allow_html=True)
    st.markdown("<div style='height:1px;background:#26394D;margin:3px 0 6px'></div>",unsafe_allow_html=True)

    # Row 1: fixed-height cards, balanced columns.
    log_col,vision_col,grip_col=st.columns([1.0,1.35,1.0],gap="small")
    with log_col:
        with st.container(border=True):
            title("📋","Real-Time System Log")
            if st.session_state.activity:
                st.dataframe(pd.DataFrame(st.session_state.activity[:5]),hide_index=True,use_container_width=True,height=238)
            else:
                st.markdown("<div style='height:238px;line-height:2.0;color:#D9E3ED;font-size:14px;padding-top:8px'>🟢 &nbsp;Software initialised<br>🟡 &nbsp;Arduino awaiting connection<br>🟡 &nbsp;Sensor calibration pending<br>⚪ &nbsp;No grip trials recorded</div>",unsafe_allow_html=True)
    with vision_col:
        with st.container(border=True):
            title("📷","Live AI Vision")
            st.caption("Direct laptop camera mode · run SlipLearn on your laptop for reliable live detection.")
            cam_start, cam_stop = st.columns(2)
            with cam_start:
                if st.button("START CAMERA", key="overview_local_camera_start", use_container_width=True):
                    camera_ok = st.session_state.vision.start() if cv2 is not None else False
                    st.session_state.camera_running = bool(camera_ok)
                    log_event("Laptop camera started" if camera_ok else "Laptop camera could not open")
                    if not camera_ok:
                        st.error(st.session_state.vision.camera_error or "Camera access requires the local Windows launcher; the hosted website cannot access your laptop camera directly.")
            with cam_stop:
                if st.button("STOP CAMERA", key="overview_local_camera_stop", use_container_width=True):
                    st.session_state.vision.stop()
                    st.session_state.camera_running = False
                    log_event("Laptop camera stopped")
            @st.fragment(run_every="200ms")
            def overview_camera_preview():
                frame, detections = st.session_state.vision.read() if st.session_state.camera_running else (None, [])
                if frame is not None:
                    if cv2 is not None:
                        st.image(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), use_container_width=True)
                    else:
                        st.warning("OpenCV is unavailable in this cloud runtime. Use the local launcher for laptop-camera access.")
                    st.session_state.detections = detections
                    model_label = st.session_state.vision.model_name
                    st.caption(f"LIVE · {len(detections)} detections · Model: {model_label}")
                    if detections:
                        st.dataframe(pd.DataFrame(detections), use_container_width=True, hide_index=True)
                elif st.session_state.camera_running:
                    st.warning("Camera started; waiting for the first frame.")
                else:
                    st.markdown("<div style='height:185px;background:#101C2A;border-radius:7px;border:1px solid #293D51;display:flex;align-items:center;justify-content:center;color:#91A2B5;font-size:14px'>Laptop camera is stopped</div>", unsafe_allow_html=True)
            overview_camera_preview()
            st.caption(f"Vision model: {st.session_state.vision.model_name}. YOLO recognises common pretrained classes; custom project objects require training.")
            if st.session_state.vision.model_error:
                st.warning(st.session_state.vision.model_error)
    with grip_col:
        with st.container(border=True):
            title("🧠","Predictive Grip Analysis")
            st.plotly_chart(gauge(st.session_state.grip_target,"Grip Command","%",100,"#20CFA4",220),use_container_width=True,config={"displayModeBar":False})
            st.caption("Target force · Not calibrated")
            st.caption("Slip probability · Not measured")
            st.caption("Grip status · Simulation")

    # Row 2: equal-height meters and health.
    force_col,servo_col,health_col=st.columns([1.15,1.45,1.0],gap="small")
    with force_col:
        with st.container(border=True):
            title("📈","Force & Sensor Status")
            cols=st.columns(3,gap="small")
            for col,label,colr in zip(cols,["FSR 1","FSR 2","Vibration"],["#20CFA4","#F2B943","#8496A9"]):
                with col:
                    st.markdown(f"<div style='text-align:center;color:#DCE6F0;font-size:12px;font-weight:600;white-space:nowrap;margin:2px 0 0'>{label}</div>",unsafe_allow_html=True)
                    st.plotly_chart(gauge(0,"","%",100,colr,112),use_container_width=True,config={"displayModeBar":False},key=f"fsr_meter_{label}")
    with servo_col:
        with st.container(border=True):
            title("⚙️","Servo Position Monitoring")
            cols=st.columns(4,gap="small")
            names=["S1 (Base)","S2 (Shoulder)","S3 (Elbow)","S4 (Gripper)"]
            for col,label in zip(cols,names):
                with col:
                    st.markdown(f"<div style='text-align:center;color:#DCE6F0;font-size:11px;font-weight:600;white-space:nowrap;margin:2px 0 0'>{label}</div>",unsafe_allow_html=True)
                    st.plotly_chart(gauge(0,"","°",180,"#20C7B7",112),use_container_width=True,config={"displayModeBar":False},key=f"servo_meter_{label}")
    with health_col:
        with st.container(border=True):
            title("🛡️","System Health")
            health_items = [
                ("Arduino Uno R3", "SIMULATION · NOT CONNECTED", "amber"),
                ("Camera", "STOPPED", "amber"),
                ("Power (5V)", "NOT MONITORED", "amber"),
                ("Safety status", "AWAITING HARDWARE TEST", "amber")
            ]
            for label, value, state in health_items:
                st.markdown(
                    f"<div style='display:flex;flex-direction:column;gap:2px;background:linear-gradient(110deg,#20354A,#1B2D40);border:1px solid #3A536B;border-left:4px solid #F0B84B;border-radius:9px;padding:6px 9px;margin:3px 0;color:#F4F8FC;box-shadow:0 3px 9px rgba(0,0,0,.12)'>"
                    f"<span style='font-size:12px;line-height:1.15;font-weight:750;color:#F5F8FC'>{label}</span>"
                    f"<span style='font-size:10px;line-height:1.15;font-weight:750;letter-spacing:.25px;color:#FFD27A'>● {value}</span></div>",
                    unsafe_allow_html=True
                )

    # Row 3: charts use the same card height and aligned baselines.
    perf_col,trend_col,object_col=st.columns([1.0,1.2,1.0],gap="small")
    with perf_col:
        with st.container(border=True):
            title("📊","Grip Performance Analytics")
            fig=go.Figure(go.Pie(values=[1],labels=["No trials"],hole=.68,marker_colors=["#35495B"],textinfo="none",sort=False))
            fig.update_layout(height=118,showlegend=False,margin=dict(l=0,r=0,t=0,b=0),paper_bgcolor="#192A3B",annotations=[dict(text="0<br><span style='font-size:10px'>Attempts</span>",x=.5,y=.5,showarrow=False,font=dict(size=19,color="#F2F6FA"))])
            st.plotly_chart(fig,use_container_width=True,config={"displayModeBar":False})
            st.caption("Trial analytics pending real tests")
    with trend_col:
        with st.container(border=True):
            title("📉","Force Trend (Real-Time)")
            fig=go.Figure()
            fig.update_layout(height=118,margin=dict(l=32,r=5,t=3,b=20),paper_bgcolor="#192A3B",plot_bgcolor="#152638",font=dict(size=9,color="#DCE6F0"),xaxis=dict(title="Time (s)",gridcolor="#2B4054",title_font=dict(size=9)),yaxis=dict(title="Force (N)",range=[0,1],gridcolor="#2B4054",title_font=dict(size=9)),showlegend=False)
            st.plotly_chart(fig,use_container_width=True,config={"displayModeBar":False})
            st.caption("Awaiting calibrated FSR samples")
    with object_col:
        with st.container(border=True):
            title("📊","Object-wise Grip Results")
            fig=go.Figure()
            fig.update_layout(height=118,margin=dict(l=35,r=5,t=3,b=20),paper_bgcolor="#192A3B",plot_bgcolor="#152638",font=dict(size=9,color="#DCE6F0"),xaxis=dict(title="Object",gridcolor="#2B4054",title_font=dict(size=9)),yaxis=dict(title="Success %",range=[0,100],gridcolor="#2B4054",title_font=dict(size=9)),showlegend=False)
            st.plotly_chart(fig,use_container_width=True,config={"displayModeBar":False})
            st.caption("Awaiting verified grip trials")

elif page=="Live AI Vision":
    title("◎","Live AI Vision","Uses your laptop's camera through your browser. Allow camera permission when Chrome asks.")
    st.info("Open this page on your laptop in Chrome or Edge. The browser sends camera frames to the dashboard over the secure connection; no separate webcam is required.")
    if cv2 is None:
        st.warning("Camera vision is unavailable in this cloud runtime because OpenCV did not load. The dashboard and simulation remain available. For camera use, run START_SLIPLEARN_LOCAL.bat on your laptop.")
        ctx = None
    else:
        ctx = webrtc_streamer(
                key="sliplearn-laptop-camera",
            video_processor_factory=BrowserCameraProcessor,
            media_stream_constraints={"video": True, "audio": False},
            rtc_configuration={
                "iceServers": [
                    {"urls": ["stun:stun.l.google.com:19302"]},
                    {"urls": ["stun:stun1.l.google.com:19302"]},
                ]
            },
            video_html_attrs={
                        "controls": False,
                        "autoPlay": True,
                        "playsInline": True,
                        "muted": True,
                    },
            
            async_processing=True,
        )
        if ctx is not None and ctx.video_processor:
        detections = ctx.video_processor.latest_detections
        frame_count = ctx.video_processor.frame_count
        st.session_state.detections = detections
        st.caption(f"Camera frames processed: {frame_count}")
        st.caption(f"Vision model: {ctx.video_processor.vision.model_name}")
        if ctx.video_processor.vision.model_error:
            st.warning(ctx.video_processor.vision.model_error)
        if frame_count == 0:
            st.warning("Camera has started, but no video frames have arrived yet. Check browser permission and network connection.")
        elif detections:
            st.success(f"Live camera active · {len(detections)} object candidates detected")
            st.dataframe(pd.DataFrame(detections), use_container_width=True, hide_index=True)
        else:
            st.caption("Live camera active · no object candidates detected in the current frame.")
    elif ctx is not None:
        st.caption("Camera is waiting for browser permission or has not started.")
        st.info("If the connection warning remains, stop the camera, reload this page, and start it again. Some school, office, VPN, or mobile networks block direct WebRTC traffic and require a TURN relay; a public STUN server cannot fix every network.")
    st.caption("Current vision stage detects object-shaped contours only. Trained bottle/cup/book recognition is a later software step.")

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
