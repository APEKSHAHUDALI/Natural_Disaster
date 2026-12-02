import { useEffect, useRef } from "react";
import * as echarts from "echarts";

interface EChartProps {
  option: echarts.EChartsCoreOption;
  height?: number | string;
  theme: "dark" | "light";
  onPointClick?: (params: unknown) => void;
}

export function EChart({ option, height = 300, theme, onPointClick }: EChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const clickRef = useRef(onPointClick);
  clickRef.current = onPointClick;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = echarts.init(el, theme === "dark" ? "dark" : undefined, {
      renderer: "canvas",
    });
    chartRef.current = chart;

    chart.on("click", (params) => {
      clickRef.current?.(params);
    });

    const ro = new ResizeObserver(() => {
      chart.resize();
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, [theme]);

  useEffect(() => {
    if (!chartRef.current) return;
    chartRef.current.setOption(
      {
        backgroundColor: "transparent",
        textStyle: {
          fontFamily: "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
        },
        ...option,
      },
      { notMerge: true },
    );
  }, [option, theme]);

  return <div ref={containerRef} style={{ width: "100%", height }} />;
}
