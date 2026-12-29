<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>湖畔夜跑 · 五路回放 | 第 1000 课</title>
<style>
*{box-sizing:border-box}
:root{color-scheme:dark;--fg:#eef3ef;--teal:#85e5d6;--sand:#ffbe62;--line:#2a4758}
body{margin:0;background:#071d2c;color:var(--fg);font:16px/1.65 system-ui,"PingFang SC",sans-serif}
main{max-width:1160px;margin:auto;padding:2em 4%}
h1,h2,p{margin:0}
h1{font-size:clamp(2rem,5vw,3.8rem);font-weight:750;letter-spacing:.06em}
h2{font-size:1.1em}
small,.note{color:#b4c9d2}
header,nav,section,article,.media{display:flex;align-items:center;gap:1em}
header,article{justify-content:space-between}
header{padding-bottom:1.3em}
header>div:nth-child(2){text-align:right}
#clock{color:var(--sand);font:800 clamp(2em,5vw,4em)/1 system-ui;letter-spacing:-.05em}
.kicker{font-weight:700;font-size:.8em;color:var(--teal);letter-spacing:.16em}
nav{gap:.4em;margin:0 0 1.5em}
button,select{font:inherit;color:inherit;background:#103447;border:1px solid var(--line);border-radius:10px;padding:.58em .8em;cursor:pointer}
button:hover,button:focus-visible,select:focus-visible{border-color:var(--sand)}
nav button{flex:1}
button[aria-pressed=true]{color:#071d2c;background:var(--teal);font-weight:700}
section{background:#0c2c40;padding:1em 1.5em;border-radius:14px}
section b{font-size:1.5em;color:var(--teal);white-space:nowrap}
section.alert b{color:var(--sand)}
.media{align-items:stretch;margin:1em auto}
.media div{width:50%;min-width:0}
iframe,video{display:block;width:100%;border:0;border-radius:12px;background:black;aspect-ratio:3/2;margin:.45em 0}
a{color:var(--teal)}
article{padding:.84em 0;border-top:1px solid var(--line);flex-wrap:wrap}
article strong{color:var(--sand)}
article h2{min-width:6em}
article span{margin-right:auto}
details{border-top:1px solid var(--line);margin-top:.4em;padding-top:1em}
summary{cursor:pointer;color:var(--teal)}
footer{margin-top:1.4em;font-size:.85em;color:#a8c7ca}
@media(max-width:700px){
main{padding:1.25em 5%}nav{display:grid;grid-template-columns:repeat(3,1fr)}button{padding:.55em .18em;font-size:.88em}
.media{display:block}.media div{width:100%;margin-top:1em}
article,section{gap:.5em}
section{display:block;padding:1em}select{width:100%}
header{gap:.3em}h1{font-size:1.65em}
}
</style>
<main>
<header>
<div><div class="kicker">AI INFRA　/　1000</div><h1>湖畔夜跑</h1><small>10 月 18 日 · 星湾公园东门 · 5 km</small></div>
<div><small id="rev"></small><div id="clock"></div></div>
</header>
<nav aria-label="选择演练阶段">
<button>1 原定</button><button>2 断网</button><button>3 重连</button><button>4 故障</button><button>5 回退</button>
</nav>
<section aria-live="polite"><b id="status"></b><p id="reason"></p></section>
<div class="media">
<div><h2>海报　<a id="open" target="_blank" rel="noopener">放大核对 ↗</a></h2><iframe id="poster" title="比赛海报"></iframe></div>
<div><h2>短片　<a id="caption" target="_blank" rel="noopener">字幕文件 ↗</a></h2><video id="clip" controls playsinline preload="auto"></video></div>
</div>
<article><h2>第二条字幕</h2><span id="cue"></span><button id="seek">停在第 5 秒</button></article>
<article><h2>问答</h2><select aria-label="试问一句"></select><strong id="answer"></strong></article>
<article><h2>模拟手机</h2><span id="phoneRev"></span><strong id="phone"></strong></article>
<article><h2>播报稿</h2><span id="voice"></span><button id="read">本机朗读</button></article>
<div class="note" id="voiceStatus" role="status"></div>
<details><summary>试着完成第 1000 课</summary>
<p>先选断网，检查旧时刻是否被遮住。选重连，读出新的手机版本。播放短片，在第 5 秒对照海报和第二条字幕。选故障，找出唯一错项。最后选回退，解释为什么不能回到 19:30。</p>
<p>在工程目录运行 <code>python3 -B lab.py replay my-run</code>，再运行 <code>python3 -B lab.py verify my-run</code>，核对实际生成的文件。每次回放请用新目录。</p>
</details>
<footer>虚构赛事 · 单机演练快照 · 文字与素材由课程工程生成 · 页面展示生成时的结果，改动文件后须重新验收。手机为本地模拟，语音仅验播报稿。</footer>
</main>
<script>
const frames=FRAMES_PLACEHOLDER;
const el=s=>document.querySelector(s);
const buttons=[...document.querySelectorAll("nav button")];
const synth=window.speechSynthesis;
let active;
for(const q of Object.keys(frames[0].answers))el("select").add(new Option(q,q));
el("select").value="几点开跑";
el("select").onchange=()=>el("#answer").textContent=active.answers[el("select").value];
el("#read").onclick=()=>{
 const status=el("#voiceStatus");
 const voice=synth?.getVoices().find(v=>v.localService&&/^zh[-_]CN/i.test(v.lang));
 if(!voice){status.textContent="没有检测到本机简体中文语音，请按稿核读。";return;}
 synth.cancel();
 const u=new SpeechSynthesisUtterance(el("#voice").textContent);
 u.lang=voice.lang;u.voice=voice;
 u.onerror=()=>status.textContent="未完成朗读，请检查本地语音或按稿核读。";
 synth.speak(u);
};
el("#seek").onclick=()=>{const v=el("#clip");v.pause();v.currentTime=5;v.scrollIntoView({block:"center"})};
function choose(i){
 if(synth)synth.cancel();
 active=frames[i];
 buttons.forEach((b,n)=>b.setAttribute("aria-pressed",String(i===n)));
 for(const id of ["rev","clock","status","reason","voice","phone","phoneRev","cue"])el("#"+id).textContent=active[id];
 el("section").className=active.ok?"":"alert";
 el("#voiceStatus").textContent="";
 el("#poster").src=el("#open").href=active.poster;
 el("#clip").src=active.clip;
 el("#caption").href=active.caption;
 el("select").onchange();
}
buttons.forEach((b,i)=>b.onclick=()=>choose(i));
choose(0);
</script>
</html>
