import React, { useState, useEffect } from 'react';
import { ChevronLeft, ChevronRight, AlertCircle, Calendar, ShieldAlert, BadgeInfo } from 'lucide-react';

export default function EconomicCalendar({ data }) {
  const [events, setEvents] = useState([]);
  const [carouselIndex, setCarouselIndex] = useState(0);

  useEffect(() => {
    fetchEvents();
    // Fetch every 30 seconds to keep calendar updated
    const interval = setInterval(fetchEvents, 30000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    // Also update from WebSocket data if available
    if (data?.economic_calendar) {
      setEvents(data.economic_calendar);
    }
  }, [data?.economic_calendar]);

  const fetchEvents = async () => {
    try {
      const response = await fetch('http://localhost:5000/api/economic-calendar?hours=48');
      const result = await response.json();
      setEvents(result.events || []);
    } catch (error) {
      console.error('Error fetching economic calendar:', error);
    }
  };

  const getImpactColor = (impact) => {
    if (impact >= 3) return 'bg-rose-500/10 text-rose-400 border-rose-500/20';
    if (impact >= 2) return 'bg-amber-500/10 text-amber-400 border-amber-500/20';
    return 'bg-slate-500/10 text-slate-400 border-slate-500/10';
  };

  const getImpactText = (impact) => {
    if (impact >= 3) return 'HIGH VOLATILITY';
    if (impact >= 2) return 'MEDIUM RISK';
    return 'LOW RISK';
  };

  const carouselEvents = events.slice(0, 5);
  const currentEvent = carouselEvents[carouselIndex] || null;

  const handlePrevious = () => {
    setCarouselIndex((prev) => (prev === 0 ? carouselEvents.length - 1 : prev - 1));
  };

  const handleNext = () => {
    setCarouselIndex((prev) => (prev === carouselEvents.length - 1 ? 0 : prev + 1));
  };

  return (
    <div className="space-y-8">
      {/* Carousel Header & Main Panel */}
      {carouselEvents.length > 0 ? (
        <div className="glass-panel overflow-hidden border border-white/5 shadow-2xl bg-gradient-to-br from-slate-950/20 to-slate-900/10 relative">
          <div className="absolute top-0 left-0 right-0 h-[1px] bg-gradient-to-r from-transparent via-cyan-500/20 to-transparent" />
          
          <div className="relative p-6 flex flex-col items-center justify-center min-h-[16rem] text-center">
            {currentEvent && (
              <div className="w-full max-w-xl space-y-4">
                <div className="flex justify-center">
                  <span className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-[10px] font-mono font-bold border uppercase tracking-wider ${getImpactColor(currentEvent.impact)}`}>
                    {currentEvent.impact >= 3 && <ShieldAlert size={10} className="animate-pulse" />}
                    {getImpactText(currentEvent.impact)}
                  </span>
                </div>
                
                <h2 className="text-2xl font-bold text-white tracking-tight font-tech leading-tight max-w-lg mx-auto">
                  {currentEvent.name}
                </h2>
                
                <p className="text-sm font-mono text-cyan-400/90">{currentEvent.country} Market Feed</p>
                
                <p className="text-xs text-slate-500 font-mono">
                  Release Schedule: {new Date(currentEvent.time).toLocaleString('en-US', {
                    weekday: 'short',
                    month: 'short',
                    day: 'numeric',
                    hour: '2-digit',
                    minute: '2-digit',
                    timeZoneName: 'short'
                  })}
                </p>
              </div>
            )}
          </div>

          {/* Event Details Grid */}
          {currentEvent && (
            <div className="px-6 py-5 bg-black/30 border-t border-white/5">
              <div className="grid grid-cols-3 gap-4 text-center font-mono">
                <div className="space-y-1">
                  <span className="text-[10px] text-slate-500 uppercase tracking-widest block">Previous</span>
                  <span className="text-sm font-bold text-cyan-400 font-tech">
                    {currentEvent.previous || 'N/A'}
                  </span>
                </div>
                <div className="space-y-1 border-x border-white/5">
                  <span className="text-[10px] text-slate-500 uppercase tracking-widest block">Forecast</span>
                  <span className="text-sm font-bold text-amber-400 font-tech">
                    {currentEvent.forecast || 'N/A'}
                  </span>
                </div>
                <div className="space-y-1">
                  <span className="text-[10px] text-slate-500 uppercase tracking-widest block">Actual Release</span>
                  <span className="text-sm font-bold text-emerald-400 font-tech animate-pulse">
                    {currentEvent.actual || 'Pending'}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Carousel Controls */}
          <div className="flex items-center justify-between px-6 py-4 bg-black/40 border-t border-white/5 text-slate-400">
            <button
              onClick={handlePrevious}
              className="p-2 bg-white/5 hover:bg-white/10 hover:text-white border border-white/5 rounded-xl transition-all duration-200"
            >
              <ChevronLeft size={16} />
            </button>
            
            <div className="flex gap-2">
              {carouselEvents.map((_, idx) => (
                <button
                  key={idx}
                  onClick={() => setCarouselIndex(idx)}
                  className={`h-1.5 rounded-full transition-all duration-300 ${
                    idx === carouselIndex ? 'bg-cyan-400 w-6' : 'bg-slate-800 w-1.5'
                  }`}
                />
              ))}
            </div>
            
            <button
              onClick={handleNext}
              className="p-2 bg-white/5 hover:bg-white/10 hover:text-white border border-white/5 rounded-xl transition-all duration-200"
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
      ) : (
        <div className="p-12 glass-panel border border-white/5 rounded-2xl text-center text-slate-500 font-mono text-xs">
          Syncing economic schedule...
        </div>
      )}

      {/* Grid view lists */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Full Calendar List (Span 2) */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center gap-2 mb-2">
            <Calendar size={18} className="text-cyan-400" />
            <h2 className="text-lg font-bold text-white font-tech uppercase tracking-wider">📅 Full Calendar (Next 48h)</h2>
          </div>
          
          {events.length > 0 ? (
            <div className="space-y-3.5 max-h-[28rem] overflow-y-auto pr-2 no-scrollbar">
              {events.map((event, idx) => {
                const isActive = idx === carouselIndex && idx < 5;
                return (
                  <div
                    key={idx}
                    className={`p-4 rounded-xl border transition-all duration-300 cursor-pointer ${
                      isActive
                        ? 'bg-cyan-500/[0.03] border-cyan-500/35 shadow-[0_0_20px_rgba(6,182,212,0.05)]'
                        : 'bg-slate-950/20 border-white/5 hover:border-white/10 hover:bg-white/[0.01]'
                    }`}
                    onClick={() => {
                      if (idx < 5) setCarouselIndex(idx);
                    }}
                  >
                    <div className="flex items-start justify-between gap-4 font-mono">
                      <div className="space-y-2 flex-1">
                        <div className="flex items-center gap-2.5">
                          <span className={`px-2 py-0.5 rounded text-[9px] font-bold border uppercase tracking-wider ${getImpactColor(event.impact)}`}>
                            {getImpactText(event.impact).split(' ')[0]}
                          </span>
                          <h3 className="text-slate-200 font-bold font-tech text-xs tracking-tight">{event.name}</h3>
                        </div>
                        <p className="text-[10px] text-slate-500">
                          {event.country} • {new Date(event.time).toLocaleTimeString()}
                        </p>
                      </div>
                      
                      <div className="text-right text-[10px] space-y-0.5 text-slate-500 bg-black/20 p-2 rounded-lg border border-white/5 min-w-[5rem]">
                        <p>
                          <span className="text-amber-400">F:</span> {event.forecast || 'N/A'}
                        </p>
                        <p>
                          <span className="text-slate-400">P:</span> {event.previous || 'N/A'}
                        </p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="p-8 glass-panel border border-white/5 rounded-2xl text-center text-slate-500 font-mono text-xs">
              No upcoming events on the schedule
            </div>
          )}
        </div>

        {/* Diagnostic Tips Card (Span 1) */}
        <div className="space-y-4">
          <div className="flex items-center gap-2 mb-2">
            <BadgeInfo size={18} className="text-cyan-400" />
            <h2 className="text-lg font-bold text-white font-tech uppercase tracking-wider">Trading Risk Advisory</h2>
          </div>
          
          <div className="glass-panel p-6 border border-white/5 bg-gradient-to-br from-slate-950/20 to-slate-900/10 space-y-4 shadow-xl">
            <div className="flex items-center gap-2 text-sm font-bold text-white font-tech uppercase border-b border-white/5 pb-3">
              <AlertCircle size={16} className="text-amber-400" />
              <span>News Protocol Rules</span>
            </div>
            
            <ul className="space-y-3.5 text-xs text-slate-400 font-mono leading-relaxed">
              <li className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">•</span>
                <span><strong>High Impact Rules</strong>: Auto-engine blocks open execution 15m pre/post economic reports.</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">•</span>
                <span><strong>Spread Widening</strong>: Execution slippage alert is highly likely during red folder releases.</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">•</span>
                <span><strong>Deviation Bias</strong>: Engine calculates trade entries based on forecast vs actual deviation.</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">•</span>
                <span><strong>Equity Shielding</strong>: Recommended trailing margin buffer width increase by 50% during major news.</span>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
