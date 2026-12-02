import { useEffect, useRef, useState } from 'react'
import { AudioLines, CheckCircle2, Circle, Eye, EyeOff, LoaderCircle, LockKeyhole, Mic, MicOff, Radio, ShieldCheck, XCircle } from 'lucide-react'

type Step = { label: string; state: 'waiting' | 'active' | 'done' }
type ToolItem = { name: string; args: Record<string, unknown>; result: string; is_error: boolean }
const API_BASE = (import.meta.env.VITE_API_BASE_URL || window.location.origin).replace(/\/$/, '')

export default function App() {
  const [token, setToken] = useState('')
  const [showToken, setShowToken] = useState(false)
  const [auth, setAuth] = useState<'idle'|'checking'|'ok'|'failed'>('idle')
  const [authMessage, setAuthMessage] = useState('')
  const [recording, setRecording] = useState(false)
  const [status, setStatus] = useState('')
  const [userText, setUserText] = useState('')
  const [assistantText, setAssistantText] = useState('')
  const [tools, setTools] = useState<ToolItem[]>([])
  const [steps, setSteps] = useState<Step[]>([])
  const [error, setError] = useState('')
  const wsRef = useRef<WebSocket | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const contextRef = useRef<AudioContext | null>(null)
  const sourceRef = useRef<AudioWorkletNode | null>(null)
  const playbackCursor = useRef(0)
  const spokenRef = useRef(false)

  useEffect(() => () => { stopCapture(); wsRef.current?.close(); contextRef.current?.close() }, [])

  async function confirmToken() {
    setAuth('checking'); setAuthMessage(''); setError('')
    try {
      const response = await fetch(`${API_BASE}/v1/auth/verify`, { method: 'POST', headers: { Authorization: `Bearer ${token}` } })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Authentication failed')
      setAuth('ok'); setAuthMessage('Authentication successful. You can start speaking.')
    } catch (e) {
      setAuth('failed'); setAuthMessage(e instanceof Error ? e.message : 'Authentication failed')
    }
  }

  function setStep(label: string) {
    setSteps(old => {
      const done = old.map(s => ({ ...s, state: 'done' as const }))
      return [...done, { label, state: 'active' }]
    })
  }
  function finishSteps() { setSteps(old => old.map(s => ({ ...s, state: 'done' }))) }

  function playPCM(buffer: ArrayBuffer) {
    const ctx = contextRef.current
    if (!ctx) return
    const pcm = new Int16Array(buffer)
    const audio = ctx.createBuffer(1, pcm.length, 24000)
    const channel = audio.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) channel[i] = pcm[i] / 32768
    const source = ctx.createBufferSource(); source.buffer = audio; source.connect(ctx.destination)
    const startAt = Math.max(ctx.currentTime + 0.025, playbackCursor.current)
    source.start(startAt); playbackCursor.current = startAt + audio.duration
  }

  async function startCapture() {
    setError(''); setUserText(''); setAssistantText(''); setTools([]); setSteps([]); setStatus('Connecting…'); spokenRef.current = false; playbackCursor.current = 0
    try {
      const wsUrl = API_BASE.replace(/^http/, 'ws') + '/v1/voice/stream'
      const ws = new WebSocket(wsUrl); ws.binaryType = 'arraybuffer'; wsRef.current = ws
      await new Promise<void>((resolve, reject) => {
        ws.onopen = () => { ws.send(JSON.stringify({ type: 'auth', token })); resolve() }
        ws.onerror = () => reject(new Error('Could not connect to the voice server'))
      })
      ws.onmessage = event => {
        if (event.data instanceof ArrayBuffer) { playPCM(event.data); setStatus('Speaking'); if (!spokenRef.current) { spokenRef.current = true; setStep('Speaking response') }; return }
        const msg = JSON.parse(event.data)
        if (msg.type === 'authenticated') { ws.send(JSON.stringify({ type: 'start' })); return }
        if (msg.type === 'status') { setStatus(msg.message || msg.status); if (msg.status === 'processing') setStep('Understanding your request'); return }
        if (msg.type === 'transcript') {
          if (msg.role === 'user') setUserText(old => old + msg.text)
          else setAssistantText(old => old + msg.text)
          if (msg.role === 'assistant') setStep('Preparing spoken response')
          return
        }
        if (msg.type === 'tool_start') { setStep(`Using tool: ${msg.name}`); setTools(old => [...old, { name: msg.name, args: {}, result: 'Running…', is_error: false }]); return }
        if (msg.type === 'tool_complete') { setTools(old => old.map((t, i) => i === old.length - 1 ? { ...t, result: msg.is_error ? 'Tool failed' : 'Completed', is_error: msg.is_error } : t)); return }
        if (msg.type === 'tools') setTools(msg.items || [])
        if (msg.type === 'done') { finishSteps(); setStatus('Completed'); setRecording(false); stopCapture(); ws.close(); return }
        if (msg.type === 'error') { setError(msg.message || 'Voice processing failed'); setRecording(false); stopCapture() }
      }
      ws.onclose = event => { if (event.code === 4401) { setAuth('failed'); setAuthMessage('Authentication failed') } }
      const media = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      streamRef.current = media
      const ctx = new AudioContext(); contextRef.current = ctx; await ctx.audioWorklet.addModule('/pcm-worklet.js')
      await ctx.resume()
      const input = ctx.createMediaStreamSource(media); const processor = new AudioWorkletNode(ctx, 'pcm-processor'); sourceRef.current = processor
      processor.port.onmessage = e => { if (ws.readyState === WebSocket.OPEN) ws.send(e.data) }
      input.connect(processor)
      setRecording(true); setStatus('Listening'); setStep('Listening to your voice')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start microphone')
      stopCapture(); wsRef.current?.close()
    }
  }

  function stopCapture() {
    sourceRef.current?.disconnect(); sourceRef.current = null
    streamRef.current?.getTracks().forEach(track => track.stop()); streamRef.current = null
  }

  function stopRecording() {
    if (!recording) return
    stopCapture(); setRecording(false); setStatus('Processing your request…'); setStep('Processing your request')
    if (wsRef.current?.readyState === WebSocket.OPEN) wsRef.current.send(JSON.stringify({ type: 'end' }))
  }

  const canRecord = auth === 'ok' && !recording && status !== 'Processing your request…' && status !== 'Speaking'
  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><AudioLines size={21}/></div><span>VOICE <b>↔</b> MCP</span></div>
      <div className="side-heading">CONNECTION</div>
      <label className="field-label" htmlFor="token">API token</label>
      <div className="token-wrap"><input id="token" value={token} onChange={e => { setToken(e.target.value); setAuth('idle'); setAuthMessage('') }} type={showToken ? 'text' : 'password'} placeholder="Enter your API token" onKeyDown={e => e.key === 'Enter' && token && confirmToken()}/><button className="eye" onClick={() => setShowToken(v => !v)} aria-label="Toggle token visibility">{showToken ? <EyeOff size={17}/> : <Eye size={17}/>}</button></div>
      <button className="confirm" disabled={!token.trim() || auth === 'checking'} onClick={confirmToken}>{auth === 'checking' ? <LoaderCircle className="spin" size={16}/> : <ShieldCheck size={16}/>} Confirm</button>
      {authMessage && <div className={`auth-message ${auth === 'ok' ? 'success' : 'failure'}`}>{auth === 'ok' ? <CheckCircle2 size={16}/> : <XCircle size={16}/>}<span>{authMessage}</span></div>}
      <div className="side-note"><LockKeyhole size={15}/><span>Your token is used to authenticate with the API. It is not stored by this page.</span></div>
      <div className="connection-bottom"><span className={`dot ${auth === 'ok' ? 'online' : ''}`}></span>{auth === 'ok' ? 'Authenticated' : 'Not connected'}</div>
    </aside>
    <main className="main">
      <header className="hero"><div className="hero-mic"><Mic size={29}/></div><h1>Voice <span>↔</span> MCP</h1><p>Speak naturally · Gemini Live · MCP tools · Spoken response</p></header>
      <section className="voice-panel">
        <div className="panel-label">VOICE INPUT</div>
        <div className={`mic-stage ${recording ? 'is-recording' : ''}`}>
          <button className={`mic-button ${recording ? 'recording' : ''}`} disabled={!recording && !canRecord} onClick={recording ? stopRecording : startCapture} aria-label={recording ? 'Stop recording' : 'Start recording'}>
            {recording ? <MicOff size={31}/> : <Mic size={31}/>}
          </button>
          <div className="mic-copy"><strong>{recording ? 'Listening to you…' : status || 'Ready when you are'}</strong><span>{recording ? 'Tap the microphone to finish your message' : auth === 'ok' ? 'Tap the microphone and start speaking' : 'Confirm your API token to enable the microphone'}</span></div>
          <div className={`live-pill ${recording ? 'active' : ''}`}><span></span>{recording ? 'LIVE' : 'VOICE'}</div>
        </div>
        {error && <div className="error-banner"><XCircle size={17}/>{error}</div>}
        {(steps.length > 0 || status) && <div className="activity-card"><div className="activity-title"><span>ACTIVITY</span><span className="activity-status">{status}</span></div>{steps.map((step, i) => <div className="step" key={i}>{step.state === 'done' ? <CheckCircle2 size={16} className="done-icon"/> : step.state === 'active' ? <LoaderCircle size={16} className="spin active-icon"/> : <Circle size={16}/>}<span className={step.state === 'active' ? 'step-active' : ''}>{step.label}</span></div>)}</div>}
        {(userText || assistantText) && <div className="conversation"><div className="panel-label">CONVERSATION</div>{userText && <div className="message user"><span className="message-label">YOU</span><p>{userText}</p></div>}{assistantText && <div className="message assistant"><span className="message-label">ASSISTANT <AudioLines size={14}/></span><p>{assistantText}</p></div>}</div>}
        {tools.length > 0 && <div className="tools-card"><div className="panel-label">MCP TOOLS</div>{tools.map((tool, i) => <div className="tool-row" key={i}><Radio size={15}/><span>{tool.name}</span><small className={tool.is_error ? 'tool-error' : ''}>{tool.result}</small></div>)}</div>}
      </section>
      <footer>Powered by Gemini Live <span>·</span> Connected through FastAPI WebSocket</footer>
    </main>
  </div>
}
