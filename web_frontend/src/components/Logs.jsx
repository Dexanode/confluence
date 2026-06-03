import React, { useState, useEffect } from 'react';
import { Filter, Download, Trash2, Search, RotateCw, Activity, Terminal } from 'lucide-react';

export default function Logs() {
  const [logs, setLogs] = useState([]);
  const [filter, setFilter] = useState('all');
  const [searchTerm, setSearchTerm] = useState('');
  const [isRefreshing, setIsRefreshing] = useState(false);

  useEffect(() => {
    fetchLogs();
    const interval = setInterval(fetchLogs, 5000); // Refresh every 5 seconds
    return () => clearInterval(interval);
  }, []);

  const fetchLogs = async () => {
    setIsRefreshing(true);
    try {
      const response = await fetch('http://localhost:5000/api/logs?limit=200');
      const result = await response.json();
      setLogs(result.logs || []);
    } catch (error) {
      console.error('Error fetching logs:', error);
    } finally {
      setIsRefreshing(false);
    }
  };

  const getLogColorClass = (level) => {
    const colors = {
      'INFO': 'text-cyan-400 border-cyan-500/20 bg-cyan-500/5',
      'WARNING': 'text-amber-400 border-amber-500/20 bg-amber-500/5',
      'ERROR': 'text-rose-400 border-rose-500/20 bg-rose-500/5'
    };
    return colors[level] || colors['INFO'];
  };

  const getLogBorderLeft = (level) => {
    const border = {
      'INFO': 'border-l-2 border-l-cyan-400',
      'WARNING': 'border-l-2 border-l-amber-400',
      'ERROR': 'border-l-2 border-l-rose-400'
    };
    return border[level] || border['INFO'];
  };

  const filteredLogs = logs.filter(log => {
    const matchFilter = filter === 'all' || log.level === filter;
    const matchSearch = log.message.toLowerCase().includes(searchTerm.toLowerCase());
    return matchFilter && matchSearch;
  });

  const exportLogs = () => {
    const csv = 'timestamp,level,message\n' + filteredLogs
      .map(log => `"${log.timestamp}","${log.level}","${log.message.replace(/"/g, '""')}"`)
      .join('\n');

    const blob = new Blob([csv], { type: 'text/csv' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `logs_${new Date().toISOString().split('T')[0]}.csv`;
    a.click();
  };

  return (
    <div className="space-y-8">
      {/* Controls panel */}
      <div className="glass-panel p-5 border border-white/5 bg-gradient-to-br from-slate-950/20 to-slate-900/10 flex flex-col md:flex-row gap-4 items-end shadow-xl">
        <div className="flex-1 w-full relative">
          <label className="block text-[10px] text-slate-500 font-mono uppercase tracking-wider mb-2">Search Message</label>
          <div className="relative">
            <input
              type="text"
              placeholder="Search logs pattern..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-10 pr-4 py-2.5 bg-black/30 border border-white/5 focus:border-cyan-500/40 rounded-xl text-slate-100 placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-cyan-500/10 text-xs font-mono transition-all duration-300"
            />
            <Search className="absolute left-3.5 top-3 w-4 h-4 text-slate-500" />
          </div>
        </div>

        <div className="w-full md:w-auto">
          <label className="block text-[10px] text-slate-500 font-mono uppercase tracking-wider mb-2">Filter Level</label>
          <div className="relative">
            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="w-full md:w-44 px-4 py-2.5 bg-black/30 border border-white/5 focus:border-cyan-500/40 rounded-xl text-slate-300 focus:outline-none focus:ring-1 focus:ring-cyan-500/10 text-xs font-mono transition-all duration-300 appearance-none cursor-pointer"
            >
              <option value="all" className="bg-[#0c1020] text-slate-300">All Levels</option>
              <option value="INFO" className="bg-[#0c1020] text-cyan-400">Info Level</option>
              <option value="WARNING" className="bg-[#0c1020] text-amber-400">Warning Level</option>
              <option value="ERROR" className="bg-[#0c1020] text-rose-400">Error Level</option>
            </select>
          </div>
        </div>

        <div className="flex gap-2 w-full md:w-auto">
          <button
            onClick={exportLogs}
            className="flex-1 md:flex-none flex items-center justify-center gap-2 px-4 py-2.5 bg-white/5 hover:bg-white/10 border border-white/5 rounded-xl text-xs font-mono text-slate-300 transition-all duration-200 active:scale-95"
          >
            <Download size={14} />
            Export CSV
          </button>

          <button
            onClick={fetchLogs}
            disabled={isRefreshing}
            className="flex-1 md:flex-none flex items-center justify-center gap-2 px-5 py-2.5 bg-gradient-to-b from-cyan-500 to-cyan-600 hover:from-cyan-400 hover:to-cyan-500 text-white font-tech text-xs font-bold rounded-xl transition-all duration-200 shadow-lg shadow-cyan-500/10 hover:shadow-cyan-400/20 active:scale-95"
          >
            <RotateCw size={14} className={isRefreshing ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {/* Logs Visualizer Panel */}
      <div className="glass-panel p-6 border border-white/5 bg-gradient-to-br from-slate-950/20 to-slate-900/10 shadow-2xl">
        <div className="flex items-center gap-2.5 mb-6 border-b border-white/5 pb-4">
          <Terminal className="text-cyan-400 w-5 h-5 animate-pulse" />
          <h2 className="text-lg font-bold text-white font-tech uppercase tracking-wider">Live System Output Terminal</h2>
        </div>

        <div className="space-y-2.5 max-h-[26rem] overflow-y-auto pr-2 no-scrollbar font-mono text-xs">
          {filteredLogs.length > 0 ? (
            filteredLogs.map((log, idx) => (
              <div
                key={idx}
                className={`p-3.5 rounded-xl border bg-black/10 transition-all duration-300 ${getLogColorClass(log.level)} ${getLogBorderLeft(log.level)}`}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 space-y-1">
                    <div className="flex items-center gap-2.5">
                      <span className="text-[9px] font-bold tracking-widest uppercase">{log.level}</span>
                      <span className="text-slate-500 text-[10px]">
                        {log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : 'N/A'}
                      </span>
                    </div>
                    <p className="text-slate-300 break-all pt-1 font-mono text-[11px] leading-relaxed">
                      {log.message}
                    </p>
                  </div>
                </div>
              </div>
            ))
          ) : (
            <div className="p-12 text-center text-slate-500 font-mono text-xs">
              No matching log outputs captured in live terminal
            </div>
          )}
        </div>
      </div>

      {/* Statistics Diagnostics Widget */}
      <div className="grid grid-cols-3 gap-6 p-5 glass-panel border border-white/5 bg-gradient-to-br from-slate-950/20 to-slate-900/10 shadow-xl font-mono text-xs">
        <div className="text-center space-y-1">
          <span className="text-slate-500 uppercase tracking-widest block">Total Captured</span>
          <span className="text-xl font-bold text-cyan-400 font-tech">{filteredLogs.length}</span>
        </div>
        <div className="text-center space-y-1 border-x border-white/5">
          <span className="text-slate-500 uppercase tracking-widest block text-rose-400">Critical Errors</span>
          <span className="text-xl font-bold text-rose-400 font-tech">
            {filteredLogs.filter(l => l.level === 'ERROR').length}
          </span>
        </div>
        <div className="text-center space-y-1">
          <span className="text-slate-500 uppercase tracking-widest block text-amber-400">Warnings</span>
          <span className="text-xl font-bold text-amber-400 font-tech">
            {filteredLogs.filter(l => l.level === 'WARNING').length}
          </span>
        </div>
      </div>
    </div>
  );
}
