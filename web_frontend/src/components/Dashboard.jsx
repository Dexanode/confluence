import React from 'react';
import { TrendingUp, TrendingDown, DollarSign, Zap, Activity } from 'lucide-react';
import CandlestickChart from './CandlestickChart';
import EconomicCalendar from './EconomicCalendar';

export default function Dashboard({ data }) {
  const status = data.status;
  const { supports, resistances } = data.levels;
  const candlesticks = data.candlesticks || [];

  return (
    <div className="space-y-6 pb-8">

      {/* Header telemetry bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-4 rounded-xl" style={{ background: 'rgba(189,147,249,.05)', border: '1px solid rgba(189,147,249,.14)' }}>
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl flex items-center justify-center relative" style={{ background: 'rgba(189,147,249,.10)', border: '1px solid rgba(189,147,249,.22)' }}>
            <Activity className="w-5 h-5 animate-spin" style={{ color: 'var(--purple)', animationDuration: '6s' }} />
            <div className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full border-2 animate-pulse" style={{ background: 'var(--green)', borderColor: 'var(--bg-deep)' }} />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight" style={{ color: 'var(--purple-bright)' }}>Confluence Trading Terminal</h1>
            <p className="text-xs flex items-center gap-1.5 mt-0.5" style={{ color: 'var(--text-mute)' }}>
              <span className="w-1.5 h-1.5 rounded-full animate-ping inline-block" style={{ background: 'var(--purple)' }} />
              Real-time market analysis · auto-trade active on XAUUSD
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 px-4 py-2 rounded-xl text-xs" style={{ background: 'rgba(255,255,255,.03)', border: '1px solid var(--border)', color: 'var(--text-dim)' }}>
          <Activity className="w-3.5 h-3.5 animate-pulse" style={{ color: 'var(--purple)' }} />
          <span>Feed: <span style={{ color: 'var(--green)' }}>99.8% stable</span></span>
          <span style={{ color: 'var(--text-mute)' }}>|</span>
          <span>S/R: <span style={{ color: 'var(--cyan)' }}>Aligned</span></span>
        </div>
      </div>

      {/* 5 Metric cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricCard label="Gold Price" value={status?.current_price ? `$${status.current_price.toFixed(2)}` : '—'} unit="XAU/USD"
          accent="yellow" icon={<span style={{ color: 'var(--yellow)', fontSize: 18 }}>✦</span>}
          sub={status?.current_price > 4500 ? '📈 BULLISH' : '📉 BEARISH'}
          subColor={status?.current_price > 4500 ? 'var(--green)' : 'var(--red)'}
        />
        <MetricCard label="Account Balance" value={status?.balance ? `$${status.balance.toFixed(2)}` : '—'} unit="Equity (USD)"
          accent="green" icon={<DollarSign className="w-4 h-4" style={{ color: 'var(--green)' }} />}
          sub="Real-time MT5" subColor="var(--text-dim)"
        />
        <MetricCard label="Open Positions" value={status?.open_positions || 0} unit="Active Trades"
          accent="orange" icon={<span style={{ color: 'var(--orange)', fontSize: 16 }}>⬡</span>}
          sub={status?.open_positions > 0 ? '⚠ Active Risk' : 'No exposure'} subColor={status?.open_positions > 0 ? 'var(--orange)' : 'var(--text-dim)'}
        />
        <MetricCard label="Trades Today" value={status?.trades_today || 0} unit="Total Runs"
          accent="pink" icon={<Zap className="w-4 h-4" style={{ color: 'var(--pink)' }} />}
          sub="Target: max 12/day" subColor="var(--text-dim)"
        />
        <MetricCard label="Win Rate" value={`${data.winrate?.winrate || 0}%`} unit={`${data.winrate?.wins || 0}W / ${data.winrate?.losses || 0}L`}
          accent="purple" icon={<TrendingUp className="w-4 h-4" style={{ color: 'var(--purple)' }} />}
          sub={data.winrate?.winrate >= 50 ? '✓ Above 50%' : '⚠ Below 50%'}
          subColor={data.winrate?.winrate >= 50 ? 'var(--green)' : 'var(--red)'}
        />
      </div>

      {/* Candlestick chart */}
      <div className="glass-panel overflow-hidden" style={{ borderColor: 'var(--border)' }}>
        <CandlestickChart candlesticks={candlesticks} />
      </div>

      {/* S/R Levels */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <LevelsPanel levels={supports} type="support" />
        <LevelsPanel levels={resistances} type="resistance" />
      </div>

      {/* Economic Calendar */}
      <div className="glass-panel overflow-hidden" style={{ borderColor: 'var(--border)' }}>
        <EconomicCalendar events={data.economic_calendar || []} highImpactSoon={data.high_impact_soon || false} />
      </div>

      {/* Footer */}
      <footer className="pt-6 border-t flex flex-col sm:flex-row items-center justify-between text-[11px] gap-3" style={{ borderColor: 'var(--border)', color: 'var(--text-mute)' }}>
        <div>
          DB latency: <span style={{ color: 'var(--cyan)' }}>12ms</span>
          <span className="mx-2" style={{ color: 'var(--border)' }}>|</span>
          Last refresh: <span style={{ color: 'var(--text-dim)' }}>{status?.last_update ? new Date(status.last_update).toLocaleTimeString() : 'N/A'}</span>
        </div>
        <div className="flex items-center gap-2">
          Mode: <span className="px-2 py-0.5 rounded uppercase font-bold text-[10px] tracking-widest" style={{ background: 'rgba(189,147,249,.10)', color: 'var(--purple)', border: '1px solid rgba(189,147,249,.22)' }}>{status?.mode || 'N/A'}</span>
        </div>
      </footer>
    </div>
  );
}

function MetricCard({ label, value, unit, icon, accent, sub, subColor }) {
  const accentMap = {
    yellow: 'rgba(241,250,140,.12)',
    green:  'rgba(80,250,123,.10)',
    orange: 'rgba(255,184,108,.10)',
    pink:   'rgba(255,121,198,.10)',
    purple: 'rgba(189,147,249,.10)',
  };
  const borderMap = {
    yellow: 'rgba(241,250,140,.22)',
    green:  'rgba(80,250,123,.20)',
    orange: 'rgba(255,184,108,.22)',
    pink:   'rgba(255,121,198,.18)',
    purple: 'rgba(189,147,249,.22)',
  };

  return (
    <div className="rounded-xl p-5 transition-all duration-200 hover:-translate-y-1" style={{ background: accentMap[accent], border: `1px solid ${borderMap[accent]}` }}>
      <div className="flex items-start justify-between">
        <div className="space-y-1 flex-1">
          <span className="text-[10px] uppercase tracking-widest font-semibold" style={{ color: 'var(--text-dim)' }}>{label}</span>
          <div className="flex items-baseline gap-1.5 pt-1.5">
            <span className="text-2xl font-bold tracking-tight leading-none" style={{ color: 'var(--text)' }}>{value}</span>
            <span className="text-[10px] tracking-widest" style={{ color: 'var(--text-mute)' }}>{unit}</span>
          </div>
        </div>
        <div className="p-2 rounded-lg" style={{ background: 'rgba(255,255,255,.04)', border: '1px solid rgba(255,255,255,.06)' }}>
          {icon}
        </div>
      </div>
      <div className="mt-4 pt-3 border-t text-[11px]" style={{ borderColor: 'rgba(255,255,255,.06)' }}>
        <span style={{ color: subColor }}>{sub}</span>
      </div>
    </div>
  );
}

function LevelsPanel({ levels, type }) {
  const isSupport = type === 'support';
  const accent = isSupport ? 'var(--green)' : 'var(--red)';
  const accentBg = isSupport ? 'rgba(80,250,123,.08)' : 'rgba(255,85,85,.08)';
  const accentBorder = isSupport ? 'rgba(80,250,123,.18)' : 'rgba(255,85,85,.18)';

  return (
    <div className="rounded-xl p-5" style={{ background: accentBg, border: `1px solid ${accentBorder}` }}>
      <div className="flex items-center justify-between mb-5 pb-3 border-b" style={{ borderColor: 'rgba(255,255,255,.06)' }}>
        <div className="flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full animate-pulse" style={{ background: accent }} />
          <h3 className="text-sm font-bold uppercase tracking-widest" style={{ color: accent }}>
            {isSupport ? 'Support Levels (S)' : 'Resistance Levels (R)'}
          </h3>
        </div>
        <span className="text-[10px] px-2 py-0.5 rounded-full uppercase tracking-wider" style={{ background: isSupport ? 'rgba(80,250,123,.12)' : 'rgba(255,85,85,.10)', color: accent, border: `1px solid ${accentBorder}` }}>
          {isSupport ? 'BUY Zone' : 'SELL Zone'}
        </span>
      </div>
      <div className="space-y-2.5">
        {levels.length > 0 ? (
          levels.slice(0, 5).map((lvl, i) => <LevelRow key={i} level={lvl} accent={accent} accentBorder={accentBorder} />)
        ) : (
          <p className="text-sm text-center py-6" style={{ color: 'var(--text-mute)' }}>No levels detected</p>
        )}
      </div>
    </div>
  );
}

function LevelRow({ level, accent, accentBorder }) {
  return (
    <div className="rounded-lg p-3.5 flex items-center justify-between transition-all duration-200 hover:brightness-110" style={{ background: 'rgba(255,255,255,.03)', border: '1px solid rgba(255,255,255,.05)' }}>
      <div className="flex items-center gap-3">
        <span className="text-[10px] px-1.5 py-0.5 rounded uppercase font-bold" style={{ background: 'rgba(255,255,255,.05)', color: accent, border: `1px solid ${accentBorder}` }}>
          {level.level_type || 'LVL'}
        </span>
        <span className="text-base font-bold" style={{ color: accent }}>${level.level?.toFixed(2)}</span>
      </div>
      <div className="flex flex-col items-end gap-1">
        <div className="flex gap-0.5">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="w-1.5 h-1.5 rounded-full" style={{ background: i < level.strength ? accent : 'rgba(255,255,255,.08)' }} />
          ))}
        </div>
        {level.is_golden && <span className="text-[10px] font-bold" style={{ color: 'var(--yellow)' }}>✦ GOLDEN</span>}
      </div>
    </div>
  );
}
