import React, { useState, useEffect } from 'react';
import { Play, Pause, Activity, Menu, X } from 'lucide-react';
import Dashboard from './components/Dashboard';
import Levels from './components/Levels';
import Trades from './components/Trades';
import Logs from './components/Logs';
import EconomicCalendar from './components/EconomicCalendar';

export default function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [botRunning, setBotRunning] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [data, setData] = useState({
    status: null,
    levels: { supports: [], resistances: [] },
    trades: [],
    events: [],
    winrate: { winrate: 0, wins: 0, losses: 0, total: 0 }
  });

  const API_BASE = '';

  useEffect(() => {
    fetchBotStatus();
    const interval = setInterval(fetchBotStatus, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleStartBot = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/bot/start`, { method: 'POST', headers: { 'Content-Type': 'application/json' } });
      const result = await res.json();
      if (result.status === 'started') { setBotRunning(true); fetchBotStatus(); }
    } catch (e) { console.error('start failed:', e); }
  };

  const handleStopBot = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/bot/stop`, { method: 'POST', headers: { 'Content-Type': 'application/json' } });
      const result = await res.json();
      if (result.status === 'stopped') { setBotRunning(false); fetchBotStatus(); }
    } catch (e) { console.error('stop failed:', e); }
  };

  const fetchBotStatus = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/status`);
      const result = await res.json();
      setData(prev => ({
        ...prev,
        status: result.status || null,
        levels: result.levels || { supports: [], resistances: [] },
        trades: result.trades || [],
        winrate: result.winrate || { winrate: 0, wins: 0, losses: 0, total: 0 }
      }));
      setBotRunning(result.bot_running || false);
    } catch (e) { /* offline */ }
  };

  const navItems = [
    { id: 'dashboard', label: 'Dashboard',    icon: '◈' },
    { id: 'levels',    label: 'Levels Matrix', icon: '▤' },
    { id: 'trades',    label: 'Positions',     icon: '◉' },
    { id: 'calendar',  label: 'Calendar',      icon: '◷' },
    { id: 'logs',      label: 'System Logs',   icon: '≡' },
  ];

  return (
    <div className="flex h-screen overflow-hidden select-none" style={{ background: 'var(--bg-deep)', color: 'var(--text)' }}>

      {/* Ambient glow orbs */}
      <div className="bg-glow-orb w-[500px] h-[500px]" style={{ top: '10%', left: '5%', background: 'rgba(189,147,249,.18)' }} />
      <div className="bg-glow-orb w-[400px] h-[400px]" style={{ top: '60%', right: '5%', background: 'rgba(255,121,198,.12)' }} />
      <div className="bg-glow-orb w-[350px] h-[350px]" style={{ bottom: '5%', left: '40%', background: 'rgba(247,201,74,.08)' }} />

      {/* Sidebar */}
      <div className={`fixed left-0 top-0 h-full z-50 transition-all duration-300 ${sidebarOpen ? 'translate-x-0 w-64' : '-translate-x-full w-64'}`}>
        <div className="h-full flex flex-col justify-between glass-panel m-2" style={{ borderColor: 'var(--border)' }}>

          <div>
            {/* Logo */}
            <div className="p-5 border-b flex items-center gap-3 relative" style={{ borderColor: 'var(--border)' }}>
              <div className="absolute top-0 left-0 right-0 h-[1px]" style={{ background: 'linear-gradient(90deg, transparent, rgba(189,147,249,.5), transparent)' }} />
              <div className="w-9 h-9 rounded-lg flex items-center justify-center" style={{ background: 'linear-gradient(135deg, rgba(189,147,249,.25), rgba(255,121,198,.15))', border: '1px solid rgba(189,147,249,.30)' }}>
                <Activity className="w-5 h-5" style={{ color: 'var(--purple)' }} />
              </div>
              <div>
                <h1 className="text-base font-bold tracking-tight" style={{ color: 'var(--purple-bright)' }}>Confluence Bot</h1>
                <p className="text-[10px] tracking-widest uppercase" style={{ color: 'var(--text-dim)' }}>QUANTUM XAU/USD</p>
              </div>
            </div>
            {/* Workspace Nav */}
            <div className="px-4 py-2 border-b flex items-center gap-1.5" style={{ borderColor: 'var(--border)' }}>
              <a href="http://localhost:3003" title="Hub" style={{ display:'grid', placeItems:'center', width:'26px', height:'20px', border:'1px solid rgba(189,147,249,.5)', borderRadius:'4px', background:'rgba(189,147,249,.12)', color:'var(--purple)', fontSize:'13px', textDecoration:'none', transition:'all .15s' }}>🏠</a>
              <span style={{ color:'var(--text-mute)', fontSize:'10px', margin:'0 2px' }}>│</span>
              {[
                { n:1, href:'http://localhost:3000', label:'Meridian' },
                { n:2, href:'http://localhost:3001', label:'Charon' },
                { n:3, href:'http://43.134.160.161:3456', label:'Polylock' },
                { n:4, href:'http://localhost:3002', label:'Confluence', active:true },
                { n:5, href:null, label:'' },
              ].map(ws => (
                ws.href ? (
                  <a key={ws.n} href={ws.href} title={ws.label} style={{ display:'grid', placeItems:'center', width:'20px', height:'20px', border:`1px solid ${ws.active ? 'rgba(80,250,123,.5)' : 'rgba(148,130,200,.2)'}`, borderRadius:'4px', background: ws.active ? 'rgba(80,250,123,.12)' : 'transparent', color: ws.active ? 'var(--green)' : 'var(--text-mute)', fontSize:'10px', textDecoration:'none', transition:'all .15s' }}>{ws.n}</a>
                ) : (
                  <span key={ws.n} style={{ display:'grid', placeItems:'center', width:'20px', height:'20px', border:'1px solid rgba(148,130,200,.1)', borderRadius:'4px', color:'var(--text-mute)', fontSize:'10px', opacity:.4 }}>{ws.n}</span>
                )
              ))}
            </div>

            {/* Nav */}
            <nav className="p-3 space-y-1">
              {navItems.map(item => {
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setActiveTab(item.id)}
                    className="w-full flex items-center gap-3 px-4 py-2.5 rounded-lg transition-all duration-200 text-sm font-medium text-left relative"
                    style={active ? {
                      background: 'rgba(189,147,249,.12)',
                      border: '1px solid rgba(189,147,249,.25)',
                      color: 'var(--purple-bright)',
                    } : {
                      border: '1px solid transparent',
                      color: 'var(--text-dim)',
                    }}
                  >
                    {active && <div className="absolute left-0 top-1/4 bottom-1/4 w-[3px] rounded-r" style={{ background: 'var(--purple)' }} />}
                    <span className="text-base w-4 text-center">{item.icon}</span>
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Bot controls */}
          <div className="p-4 border-t" style={{ borderColor: 'var(--border)', background: 'rgba(0,0,0,.22)' }}>
            <span className="text-[10px] uppercase tracking-wider block mb-2" style={{ color: 'var(--text-mute)' }}>OPERATIONAL CONTROL</span>
            <div className="grid grid-cols-2 gap-2 mb-3">
              <button
                onClick={handleStartBot}
                disabled={botRunning}
                className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold tracking-wider transition-all duration-200 disabled:opacity-30 disabled:cursor-not-allowed"
                style={{ background: 'rgba(80,250,123,.12)', border: '1px solid rgba(80,250,123,.28)', color: 'var(--green)' }}
              >
                <Play size={12} className="fill-current" /> START
              </button>
              <button
                onClick={handleStopBot}
                disabled={!botRunning}
                className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold tracking-wider transition-all duration-200 disabled:opacity-30 disabled:cursor-not-allowed"
                style={{ background: 'rgba(255,85,85,.10)', border: '1px solid rgba(255,85,85,.25)', color: 'var(--red)' }}
              >
                <Pause size={12} className="fill-current" /> STOP
              </button>
            </div>

            {/* Status pill */}
            <div className="rounded-lg p-3 transition-all duration-300" style={{
              background: botRunning ? 'rgba(80,250,123,.04)' : 'rgba(255,85,85,.04)',
              border: `1px solid ${botRunning ? 'rgba(80,250,123,.22)' : 'rgba(255,85,85,.18)'}`,
            }}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <div className="relative w-2.5 h-2.5 rounded-full" style={{ background: botRunning ? 'var(--green)' : 'var(--red)' }}>
                    <div className="absolute inset-0 rounded-full animate-ping opacity-60" style={{ background: botRunning ? 'var(--green)' : 'var(--red)' }} />
                  </div>
                  <span className="text-xs font-bold uppercase tracking-wide" style={{ color: botRunning ? 'var(--green)' : 'var(--red)' }}>
                    {botRunning ? 'ONLINE' : 'OFFLINE'}
                  </span>
                </div>
                <span className="text-[10px]" style={{ color: 'var(--text-mute)' }}>v2.4</span>
              </div>
              {data.status && (
                <div className="mt-2 pt-2 border-t space-y-1 text-[11px]" style={{ borderColor: 'var(--border)' }}>
                  <div className="flex justify-between">
                    <span style={{ color: 'var(--text-mute)' }}>XAU/USD:</span>
                    <span className="font-bold" style={{ color: 'var(--yellow)' }}>${data.status.current_price?.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span style={{ color: 'var(--text-mute)' }}>Balance:</span>
                    <span className="font-bold" style={{ color: 'var(--green)' }}>${data.status.balance?.toFixed(2)}</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Main content */}
      <div className={`flex-1 flex flex-col transition-all duration-300 ${sidebarOpen ? 'ml-[272px]' : 'ml-0'} p-3`}>

        {/* Header */}
        <header className="glass-panel px-5 py-3.5 flex items-center justify-between mb-3 relative" style={{ borderColor: 'var(--border)' }}>
          <div className="absolute top-0 left-0 right-0 h-[1px]" style={{ background: 'linear-gradient(90deg, transparent, rgba(189,147,249,.3), transparent)' }} />
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="p-2 rounded-lg transition-all duration-200"
              style={{ background: 'rgba(255,255,255,.03)', border: '1px solid var(--border)', color: 'var(--text-dim)' }}
            >
              {sidebarOpen ? <X size={16} /> : <Menu size={16} />}
            </button>
            <div>
              <p className="text-[9px] uppercase tracking-widest" style={{ color: 'var(--text-mute)' }}>CONFLUENCE SCANNER / XAUUSD</p>
              <h2 className="text-lg font-bold capitalize tracking-tight flex items-center gap-2" style={{ color: 'var(--text)' }}>
                {activeTab}
                <span className="text-[10px] px-2 py-0.5 rounded-full uppercase tracking-wider" style={{ background: 'rgba(189,147,249,.10)', color: 'var(--purple)', border: '1px solid rgba(189,147,249,.22)' }}>
                  LIVE
                </span>
              </h2>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs" style={{ background: 'rgba(255,255,255,.02)', border: '1px solid var(--border)', color: 'var(--text-dim)' }}>
              <div className="w-1.5 h-1.5 rounded-full animate-pulse" style={{ background: 'var(--purple)' }} />
              <span>Engine: Connected</span>
            </div>
            <div className="text-xs px-3 py-1.5 rounded-lg" style={{ background: 'rgba(255,255,255,.02)', border: '1px solid var(--border)', color: 'var(--text-dim)' }}>
              ⏰ {new Date().toLocaleTimeString()}
            </div>
            <div className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg font-bold" style={{ background: 'rgba(189,147,249,.07)', border: '1px solid rgba(189,147,249,.20)', color: 'var(--purple)' }}>
              <Activity size={12} className="animate-pulse" />
              <span>{data.trades?.length || 0} Open</span>
            </div>
          </div>
        </header>

        {/* Content */}
        <main className="flex-1 overflow-auto no-scrollbar glass-panel p-5" style={{ borderColor: 'var(--border)' }}>
          {activeTab === 'dashboard' && <Dashboard data={data} />}
          {activeTab === 'levels'    && <Levels data={data} />}
          {activeTab === 'trades'    && <Trades data={data} />}
          {activeTab === 'calendar'  && <EconomicCalendar data={data} />}
          {activeTab === 'logs'      && <Logs />}
        </main>
      </div>
    </div>
  );
}
