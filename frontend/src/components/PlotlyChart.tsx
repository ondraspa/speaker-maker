import React, { useEffect, useRef } from "react";
// @ts-expect-error plotly.js-basic-dist-min ships without bundled TS definitions
import Plotly from "plotly.js-basic-dist-min";

interface PlotlyChartProps {
  data: Array<Record<string, unknown>>;
  layout: Record<string, unknown>;
  style?: React.CSSProperties;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({ data, layout, style }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout = {
      paper_bgcolor: "#131926",
      plot_bgcolor: "#0e1420",
      font: { color: "#e2e8f0", size: 11.5 },
      margin: { l: 55, r: 50, t: 36, b: 46 },
      autosize: true,
      legend: { orientation: "h", y: -0.2, x: 0 },
      ...layout,
    };

    Plotly.react(el, data, mergedLayout, {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d"],
    });
  }, [data, layout]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const obs = new ResizeObserver(() => {
      if (containerRef.current) {
        Plotly.Plots.resize(containerRef.current);
      }
    });
    obs.observe(el);
    return () => {
      obs.disconnect();
      if (el) Plotly.purge(el);
    };
  }, []);

  return <div ref={containerRef} style={{ width: "100%", height: "100%", ...style }} />;
};
