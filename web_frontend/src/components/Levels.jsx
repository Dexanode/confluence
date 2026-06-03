import React, { useState } from 'react';
import { ChevronDown, ChevronUp, AlertCircle, Sparkles, TrendingUp, TrendingDown } from 'lucide-react';

export default function Levels({ data }) {
  const { supports, resistances } = data.levels;
  const [expandedSupport, setExpandedSupport] = useState(0);
  const [expandedResistance, setExpandedResistance] = useState(0);

  const getLevelBorderClass = (type, isSupport) => {
    if (isSupport) return 'hover:border-emerald-500/30 border-white/5';
    return 'hover:border-red-500/30 border-white/5';
  };

  const getLevelBadgeColor = (type) => {
    const colors = {
      'S': 'bg-emerald-500/15 text-emerald-400 border-emerald-500/20',
      'R': 'bg-red-500/15 text-red-400 border-red-500/20',
      'SBR': 'bg-orange-500/15 text-orange-400 border-orange-500/20',
      'RBS': 'bg-blue-500/15 text-blue-400 border-blue-500/20',
      '?': 'bg-slate-500/15 text-slate-400 border-slate-500/20'
    };
    return colors[type] || colors['?'];
  };

  return (
    <div className="space-y-8">
      {/* Overview stats */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 p-5 rounded-2xl bg-slate-950/40 border border-white/5 shadow-inner">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center">
            <TrendingUp className="text-emerald-400 w-4 h-4" />
          </div>
          <div>
            <p className="text-[10px] text-slate-500 font-mono uppercase tracking-wider">SUPPORT STRENGTH</p>
            <p className="text-sm font-bold text-white font-tech">{supports.length} Levels Identified</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-red-500/10 border border-red-500/20 flex items-center justify-center">
            <TrendingDown className="text-red-400 w-4 h-4" />
          </div>
          <div>
            <p className="text-[10px] text-slate-500 font-mono uppercase tracking-wider">RESISTANCE STRENGTH</p>
            <p className="text-sm font-bold text-white font-tech">{resistances.length} Levels Identified</p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Support Levels */}
        <div className="space-y-4">
          <div className="flex items-center gap-2 mb-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <h2 className="text-lg font-bold text-white font-tech uppercase tracking-wide">Support Levels (BUY 📈)</h2>
          </div>
          <div className="space-y-3">
            {supports.length > 0 ? (
              supports.map((sup, idx) => {
                const isExpanded = expandedSupport === idx;
                return (
                  <div
                    key={idx}
                    className={`bg-slate-950/20 border rounded-xl overflow-hidden transition-all duration-300 ${getLevelBorderClass(sup.level_type, true)}`}
                  >
                    <button
                      onClick={() => setExpandedSupport(isExpanded ? -1 : idx)}
                      className="w-full p-4 flex justify-between items-center hover:bg-white/[0.02] transition-colors"
                    >
                      <div className="flex items-center gap-3">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold font-mono border ${getLevelBadgeColor(sup.level_type)}`}>
                          {sup.level_type}
                        </span>
                        <div className="text-left">
                          <p className="text-base font-bold text-emerald-400 font-tech">${sup.level?.toFixed(2)}</p>
                          <p className="text-[10px] text-slate-500 font-mono mt-0.5">
                            {sup.aligned_tf?.length || 0} Timeframes Aligned
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-4">
                        <div className="flex items-center gap-2">
                          <div className="flex gap-0.5">
                            {[...Array(6)].map((_, i) => (
                              <div
                                key={i}
                                className={`w-1 h-1 rounded-full ${
                                  i < sup.strength ? 'bg-emerald-400 drop-shadow-[0_0_3px_rgba(52,211,153,0.5)]' : 'bg-slate-800'
                                }`}
                              />
                            ))}
                          </div>
                          <span className="text-[10px] text-slate-500 font-mono font-semibold">{sup.strength}/6</span>
                        </div>
                        {isExpanded ? <ChevronUp size={16} className="text-slate-400" /> : <ChevronDown size={16} className="text-slate-400" />}
                      </div>
                    </button>

                    {isExpanded && (
                      <div className="px-4 pb-4 border-t border-white/5 pt-4 space-y-3 bg-black/10">
                        <div className="grid grid-cols-2 gap-4 text-xs font-mono">
                          <div>
                            <p className="text-slate-500">TYPE</p>
                            <p className="font-semibold text-white font-tech mt-0.5">
                              {sup.level_type === 'S' ? 'Pure Support' : 'Broken Resistance'}
                            </p>
                          </div>
                          <div>
                            <p className="text-slate-500">GOLDEN ZONE</p>
                            <p className="font-semibold mt-0.5 flex items-center gap-1">
                              {sup.is_golden ? (
                                <span className="text-yellow-400 font-bold flex items-center gap-1">
                                  <Sparkles size={12} /> YES
                                </span>
                              ) : (
                                <span className="text-slate-400">NO</span>
                              )}
                            </p>
                          </div>
                        </div>
                        <div>
                          <p className="text-slate-500 text-xs font-mono">ALIGNED TIMEFRAMES</p>
                          <div className="flex flex-wrap gap-1 mt-1.5">
                            {sup.aligned_tf?.map((tf, tidx) => (
                              <span key={tidx} className="px-2 py-0.5 bg-slate-900 border border-white/5 text-[9px] font-mono text-cyan-400 font-bold rounded">
                                {tf}
                              </span>
                            ))}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            ) : (
              <div className="p-6 bg-slate-950/20 border border-white/5 rounded-xl text-center text-slate-500 font-mono text-xs">
                No support levels detected
              </div>
            )}
          </div>
        </div>

        {/* Resistance Levels */}
        <div className="space-y-4">
          <div className="flex items-center gap-2 mb-2">
            <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
            <h2 className="text-lg font-bold text-white font-tech uppercase tracking-wide">Resistance Levels (SELL 📉)</h2>
          </div>
          <div className="space-y-3">
            {resistances.length > 0 ? (
              resistances.map((res, idx) => {
                const isExpanded = expandedResistance === idx;
                return (
                  <div
                    key={idx}
                    className={`bg-slate-950/20 border rounded-xl overflow-hidden transition-all duration-300 ${getLevelBorderClass(res.level_type, false)}`}
                  >
                    <button
                      onClick={() => setExpandedResistance(isExpanded ? -1 : idx)}
                      className="w-full p-4 flex justify-between items-center hover:bg-white/[0.02] transition-colors"
                    >
                      <div className="flex items-center gap-3">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold font-mono border ${getLevelBadgeColor(res.level_type)}`}>
                          {res.level_type}
                        </span>
                        <div className="text-left">
                          <p className="text-base font-bold text-red-400 font-tech">${res.level?.toFixed(2)}</p>
                          <p className="text-[10px] text-slate-500 font-mono mt-0.5">
                            {res.aligned_tf?.length || 0} Timeframes Aligned
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-4">
                        <div className="flex items-center gap-2">
                          <div className="flex gap-0.5">
                            {[...Array(6)].map((_, i) => (
                              <div
                                key={i}
                                className={`w-1 h-1 rounded-full ${
                                  i < res.strength ? 'bg-red-400 drop-shadow-[0_0_3px_rgba(248,113,113,0.5)]' : 'bg-slate-800'
                                }`}
                              />
                            ))}
                          </div>
                          <span className="text-[10px] text-slate-500 font-mono font-semibold">{res.strength}/6</span>
                        </div>
                        {isExpanded ? <ChevronUp size={16} className="text-slate-400" /> : <ChevronDown size={16} className="text-slate-400" />}
                      </div>
                    </button>

                    {isExpanded && (
                      <div className="px-4 pb-4 border-t border-white/5 pt-4 space-y-3 bg-black/10">
                        <div className="grid grid-cols-2 gap-4 text-xs font-mono">
                          <div>
                            <p className="text-slate-500">TYPE</p>
                            <p className="font-semibold text-white font-tech mt-0.5">
                              {res.level_type === 'R' ? 'Pure Resistance' : 'Broken Support'}
                            </p>
                          </div>
                          <div>
                            <p className="text-slate-500">GOLDEN ZONE</p>
                            <p className="font-semibold mt-0.5 flex items-center gap-1">
                              {res.is_golden ? (
                                <span className="text-yellow-400 font-bold flex items-center gap-1">
                                  <Sparkles size={12} /> YES
                                </span>
                              ) : (
                                <span className="text-slate-400">NO</span>
                              )}
                            </p>
                          </div>
                        </div>
                        <div>
                          <p className="text-slate-500 text-xs font-mono">ALIGNED TIMEFRAMES</p>
                          <div className="flex flex-wrap gap-1 mt-1.5">
                            {res.aligned_tf?.map((tf, tidx) => (
                              <span key={tidx} className="px-2 py-0.5 bg-slate-900 border border-white/5 text-[9px] font-mono text-cyan-400 font-bold rounded">
                                {tf}
                              </span>
                            ))}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            ) : (
              <div className="p-6 bg-slate-950/20 border border-white/5 rounded-xl text-center text-slate-500 font-mono text-xs">
                No resistance levels detected
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Modern Legend */}
      <div className="bg-slate-950/40 border border-white/5 rounded-2xl p-6 shadow-inner">
        <h3 className="text-sm font-bold text-white font-tech uppercase tracking-wider mb-4 flex items-center gap-2">
          <AlertCircle size={16} className="text-cyan-400" />
          Technical Legends
        </h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs font-mono">
          <div className="flex items-center gap-2.5 p-3 rounded-xl bg-white/5 border border-white/5">
            <span className="px-2 py-0.5 bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 rounded font-bold text-[10px]">S</span>
            <span className="text-slate-300 font-tech font-medium">Pure Support</span>
          </div>
          <div className="flex items-center gap-2.5 p-3 rounded-xl bg-white/5 border border-white/5">
            <span className="px-2 py-0.5 bg-red-500/10 text-red-400 border border-red-500/20 rounded font-bold text-[10px]">R</span>
            <span className="text-slate-300 font-tech font-medium">Pure Resistance</span>
          </div>
          <div className="flex items-center gap-2.5 p-3 rounded-xl bg-white/5 border border-white/5">
            <span className="px-2 py-0.5 bg-orange-500/10 text-orange-400 border border-orange-500/20 rounded font-bold text-[10px]">SBR</span>
            <span className="text-slate-300 font-tech font-medium">Support Break</span>
          </div>
          <div className="flex items-center gap-2.5 p-3 rounded-xl bg-white/5 border border-white/5">
            <span className="px-2 py-0.5 bg-blue-500/10 text-blue-400 border border-blue-500/20 rounded font-bold text-[10px]">RBS</span>
            <span className="text-slate-300 font-tech font-medium">Resistance Break</span>
          </div>
        </div>
      </div>
    </div>
  );
}
