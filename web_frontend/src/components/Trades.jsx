import React, { useState, useEffect } from 'react';
import { TrendingUp, TrendingDown, DollarSign, Award, Percent, RotateCw, ShieldCheck } from 'lucide-react';

export default function Trades({ data }) {
  const [tradeHistory, setTradeHistory] = useState([]);
  const [livePositions, setLivePositions] = useState([]);
  const [isRefreshing, setIsRefreshing] = useState(false);

  useEffect(() => {
    fetchTradeHistory();
    fetchLivePositions();
    // Refresh live positions every 5s
    const interval = setInterval(fetchLivePositions, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchTradeHistory = async () => {
    try {
      const response = await fetch('http://localhost:5000/api/trades/history?limit=50');
      const result = await response.json();
      setTradeHistory(result.trades || []);
    } catch (error) {
      console.error('Error fetching trade history:', error);
    }
  };

  const fetchLivePositions = async () => {
    setIsRefreshing(true);
    try {
      const response = await fetch('http://localhost:5000/api/positions');
      const result = await response.json();
      setLivePositions(result.positions || []);
    } catch (error) {
      console.error('Error fetching positions:', error);
    } finally {
      setIsRefreshing(false);
    }
  };

  // Use live MT5 positions + data.trades fallback
  const trades = livePositions.length > 0 ? livePositions : (data.trades || []);

  // Stats: use data.winrate from API (MT5 history) if available, else calculate from trades
  const winrate = data.winrate?.winrate ?? calculateWinRate(tradeHistory);
  const totalPips = data.winrate?.total_pips ?? calculateTotalProfit(tradeHistory);
  const avgPips = data.winrate?.total > 0
    ? (data.winrate.total_pips / data.winrate.total).toFixed(1)
    : calculateAvgTrade(tradeHistory);

  return (
    <div className="space-y-8">
      {/* Top statistics overview panel */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <StatCard
          label="Win Rate Ratio"
          value={winrate}
          unit={`% (${data.winrate?.wins ?? 0}W / ${data.winrate?.losses ?? 0}L)`}
          icon={<Percent className="w-5 h-5 text-cyan-400" />}
          description="Winning trades percentage"
        />
        <StatCard
          label="Cumulative Net Profit"
          value={totalPips}
          unit="pips"
          icon={<Award className="w-5 h-5 text-emerald-400" />}
          description="Total points captured"
        />
        <StatCard
          label="Average Points/Trade"
          value={avgPips}
          unit="pips"
          icon={<DollarSign className="w-5 h-5 text-amber-400" />}
          description="Average return per execution"
        />
      </div>

      {/* Open Positions Panel */}
      <div className="glass-panel p-6 border border-white/5 bg-gradient-to-br from-slate-950/20 to-slate-900/10">
        <div className="flex items-center gap-2.5 mb-6 border-b border-white/5 pb-4">
          <span className="w-2.5 h-2.5 rounded-full bg-cyan-400 animate-pulse drop-shadow-[0_0_8px_rgba(6,182,212,0.5)]" />
          <h2 className="text-lg font-bold text-white font-tech uppercase tracking-wide">Active Open Positions ({trades.length})</h2>
        </div>
        
        {trades.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {trades.map((trade, idx) => (
              <TradeCard key={idx} trade={trade} isOpen={true} />
            ))}
          </div>
        ) : (
          <div className="p-8 bg-slate-950/30 border border-white/5 rounded-2xl text-center text-slate-500 font-mono text-xs">
            No active open trades on gold (XAUUSD) at the moment
          </div>
        )}
      </div>

      {/* Trade History Panel */}
      <div className="glass-panel p-6 border border-white/5 bg-gradient-to-br from-slate-950/20 to-slate-900/10">
        <div className="flex justify-between items-center mb-6 border-b border-white/5 pb-4">
          <div className="flex items-center gap-2.5">
            <span className="w-2.5 h-2.5 rounded-full bg-slate-400 animate-pulse" />
            <h2 className="text-lg font-bold text-white font-tech uppercase tracking-wide">Historical Executed Logs</h2>
          </div>
          <button
            onClick={fetchTradeHistory}
            disabled={isRefreshing}
            className="flex items-center gap-2 px-3 py-1.5 bg-white/5 hover:bg-white/10 border border-white/5 rounded-xl text-xs font-mono text-slate-300 transition-all active:scale-95 disabled:opacity-50"
          >
            <RotateCw size={12} className={isRefreshing ? 'animate-spin' : ''} />
            Refresh Logs
          </button>
        </div>

        {tradeHistory.length > 0 ? (
          <div className="overflow-x-auto rounded-xl border border-white/5">
            <table className="w-full text-xs font-mono">
              <thead>
                <tr className="bg-slate-950/50 border-b border-white/5 text-slate-400 font-tech font-bold uppercase tracking-wider text-left">
                  <th className="px-5 py-3.5">Ticket</th>
                  <th className="px-5 py-3.5">Direction</th>
                  <th className="px-5 py-3.5 text-right">Entry</th>
                  <th className="px-5 py-3.5 text-right">Close</th>
                  <th className="px-5 py-3.5 text-right">Net Profit</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 bg-slate-950/10">
                {tradeHistory.map((trade, idx) => (
                  <TradeRow key={idx} trade={trade} />
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-8 bg-slate-950/30 border border-white/5 rounded-2xl text-center text-slate-500 font-mono text-xs">
            No trading logs found in historical archive
          </div>
        )}
      </div>
    </div>
  );
}

function TradeCard({ trade, isOpen }) {
  const isWinning = (trade.profit_pips || 0) > 0;
  const cardBorderClass = isWinning ? 'hover:border-emerald-500/30 border-emerald-500/10 bg-emerald-500/[0.01]' : 'hover:border-rose-500/30 border-rose-500/10 bg-rose-500/[0.01]';
  const priceColor = isWinning ? 'text-emerald-400' : 'text-rose-400';
  const badgeClass = trade.direction === 'BUY' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' : 'bg-rose-500/10 text-rose-400 border-rose-500/20';

  return (
    <div className={`p-5 rounded-2xl border transition-all duration-300 relative group overflow-hidden ${cardBorderClass}`}>
      <div className="absolute top-0 right-0 w-24 h-24 bg-white/[0.01] rounded-full blur-xl pointer-events-none" />
      <div className="flex justify-between items-start relative">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <span className={`px-2 py-0.5 rounded text-[10px] font-bold border uppercase tracking-wider ${badgeClass}`}>
              {trade.direction}
            </span>
            <span className="text-cyan-400 font-bold font-mono text-xs">#{trade.ticket}</span>
          </div>
          <div className="text-[11px] text-slate-400 font-mono space-y-0.5">
            <p>Entry Price: <span className="text-white font-semibold">${trade.entry_price?.toFixed(2)}</span></p>
            {trade.current_price && (
              <p>Current Price: <span className="text-white font-semibold">${trade.current_price.toFixed(2)}</span></p>
            )}
          </div>
        </div>
        
        <div className="text-right space-y-2">
          <p className={`text-base font-bold font-tech ${priceColor} tracking-tight`}>
            {isWinning ? '+' : ''}{trade.profit_pips?.toFixed(1) || '0'} pips
          </p>
          <div className="text-[10px] text-slate-500 font-mono bg-white/5 border border-white/5 px-2 py-0.5 rounded-lg inline-block">
            SL: ${trade.sl_price?.toFixed(2)} | TP: ${trade.tp_price?.toFixed(2)}
          </div>
        </div>
      </div>
    </div>
  );
}

function TradeRow({ trade }) {
  const isWinning = (trade.profit_pips || 0) > 0;
  const rowBg = isWinning ? 'bg-emerald-500/[0.015] hover:bg-emerald-500/[0.035]' : 'bg-rose-500/[0.015] hover:bg-rose-500/[0.035]';
  const badgeClass = trade.direction === 'BUY' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' : 'bg-rose-500/10 text-rose-400 border-rose-500/20';
  const profitColor = isWinning ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold';

  return (
    <tr className={`transition-all duration-150 border-white/5 ${rowBg}`}>
      <td className="px-5 py-3.5 font-bold text-slate-300">#{trade.ticket}</td>
      <td className="px-5 py-3.5">
        <span className={`px-2 py-0.5 rounded text-[10px] font-bold border uppercase tracking-wider ${badgeClass}`}>
          {trade.direction}
        </span>
      </td>
      <td className="px-5 py-3.5 text-right font-semibold text-slate-200">${trade.entry_price?.toFixed(2)}</td>
      <td className="px-5 py-3.5 text-right font-semibold text-slate-200">${trade.close_price?.toFixed(2) || '-'}</td>
      <td className={`px-5 py-3.5 text-right font-tech text-sm ${profitColor}`}>
        {isWinning ? '+' : ''}{trade.profit_pips?.toFixed(1) || '0'} p
      </td>
      <td className="px-5 py-3.5">
        <span className={`px-2 py-0.5 rounded text-[10px] font-bold border uppercase tracking-widest ${
          trade.status === 'open'
            ? 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20'
            : 'bg-slate-500/10 text-slate-400 border-slate-500/20'
        }`}>
          {trade.status}
        </span>
      </td>
      <td className="px-5 py-3.5 text-slate-500 text-[10px]">
        {trade.entry_time ? new Date(trade.entry_time).toLocaleDateString() : '-'}
      </td>
    </tr>
  );
}

function StatCard({ label, value, unit, icon, description }) {
  return (
    <div className="glass-panel p-5 border border-white/5 hover:-translate-y-1 bg-gradient-to-br from-slate-950/20 to-slate-900/10 flex flex-col justify-between">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-[10px] text-slate-500 font-mono uppercase tracking-wider">{label}</p>
          <p className="text-2xl font-bold text-white font-tech tracking-tight mt-2 flex items-baseline gap-1">
            {value}
            <span className="text-[10px] text-slate-500 font-mono tracking-widest font-normal uppercase">{unit}</span>
          </p>
        </div>
        <div className="p-2 bg-white/5 border border-white/5 rounded-xl">
          {icon}
        </div>
      </div>
      <p className="text-[10px] text-slate-400/80 font-mono mt-4 pt-2.5 border-t border-white/5 flex items-center gap-1.5">
        <ShieldCheck size={12} className="text-cyan-400" />
        {description}
      </p>
    </div>
  );
}

function calculateWinRate(trades) {
  if (trades.length === 0) return 0;
  const wins = trades.filter(t => (t.profit_pips || 0) > 0).length;
  return ((wins / trades.length) * 100).toFixed(1);
}

function calculateTotalProfit(trades) {
  return trades.reduce((sum, t) => sum + (t.profit_pips || 0), 0).toFixed(1);
}

function calculateAvgTrade(trades) {
  if (trades.length === 0) return 0;
  return (calculateTotalProfit(trades) / trades.length).toFixed(1);
}
