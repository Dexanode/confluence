import React, { useEffect, useRef, useState } from 'react';
import { createChart } from 'lightweight-charts';
import { Activity } from 'lucide-react';

export default function CandlestickChart({ candlesticks: propCandles = [] }) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRef = useRef(null);
  const [candlesticks, setCandlesticks] = useState(propCandles);

  // Fetch candles from API if not passed as prop
  useEffect(() => {
    const fetchCandles = async () => {
      try {
        const res = await fetch('http://localhost:5000/api/candlesticks?bars=60');
        const data = await res.json();
        if (data.candlesticks?.length > 0) setCandlesticks(data.candlesticks);
      } catch (e) { console.error('Candlestick fetch error:', e); }
    };
    if (propCandles.length === 0) fetchCandles();
    const interval = setInterval(fetchCandles, 10000); // refresh every 10s
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!containerRef.current || candlesticks.length === 0) return;

    // Initialize chart with a transparent background to blend into the glass panel
    const chart = createChart(containerRef.current, {
      layout: {
        background: { color: 'transparent' },
        textColor: '#94a3b8',
        fontFamily: 'Space Grotesk, sans-serif',
      },
      width: containerRef.current.clientWidth,
      height: 320,
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderColor: 'rgba(255, 255, 255, 0.05)',
      },
      rightPriceScale: {
        borderColor: 'rgba(255, 255, 255, 0.05)',
      },
      grid: {
        horzLines: {
          color: 'rgba(255, 255, 255, 0.03)',
        },
        vertLines: {
          color: 'rgba(255, 255, 255, 0.03)',
        },
      },
    });

    chartRef.current = chart;

    // Create candlestick series with premium colors
    const series = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#ef4444',
      borderUpColor: '#10b981',
      borderDownColor: '#ef4444',
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    });

    seriesRef.current = series;

    // Format candlestick data
    const formattedData = candlesticks.map(candle => ({
      time: candle.time,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close,
    }));

    if (formattedData.length > 0) {
      series.setData(formattedData);
      chart.timeScale().fitContent();
    }

    // Handle window resize
    const handleResize = () => {
      if (containerRef.current && chart) {
        chart.applyOptions({
          width: containerRef.current.clientWidth,
        });
      }
    };

    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      chart.remove();
    };
  }, [candlesticks]);

  return (
    <div className="p-6 relative">
      <div className="flex items-center justify-between mb-5">
        <div className="flex items-center gap-2">
          <Activity className="text-cyan-400 w-5 h-5 animate-pulse drop-shadow-[0_0_6px_rgba(6,182,212,0.4)]" />
          <h3 className="text-sm font-bold text-white font-tech uppercase tracking-wider">XAUUSD Live Action (M5 Chart)</h3>
        </div>
        <div className="flex gap-1.5 font-mono text-[9px] text-slate-400 bg-white/5 border border-white/5 rounded-lg px-2.5 py-1">
          <span className="text-cyan-400 font-bold">5M</span>
          <span>•</span>
          <span>LIGHTWEIGHT CHARTS</span>
        </div>
      </div>
      <div
        ref={containerRef}
        className="w-full rounded-xl overflow-hidden bg-slate-950/20"
        style={{ height: '320px' }}
      />
    </div>
  );
}
