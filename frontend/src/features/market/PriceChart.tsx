import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { PriceSummary } from "@/api/market";
import { useLanguage } from "@/i18n/useLanguage";
import { formatMoney, formatNumber } from "@/lib/format";

interface PriceChartProps {
  data: (PriceSummary & { label: string })[];
  currency: string;
  /** Regions have long names, so they get rows; months run left to right. */
  layout: "rows" | "columns";
}

const tick = { fill: "var(--muted-foreground)", fontSize: 12 };

/** One measure, so one color and no legend. The table beside it holds the same numbers. */
export function PriceChart({ data, currency, layout }: PriceChartProps) {
  const { t, lang } = useLanguage();
  const rows = layout === "rows";
  const short = (value: unknown) => formatNumber(Math.round(Number(value)), lang);
  return (
    <div aria-hidden className="w-full" style={{ height: rows ? data.length * 44 + 8 : 260 }}>
      <ResponsiveContainer>
        <BarChart
          accessibilityLayer={false}
          data={data}
          layout={rows ? "vertical" : "horizontal"}
          margin={rows ? { right: 72 } : { top: 24 }}
        >
          <CartesianGrid stroke="var(--border)" horizontal={!rows} vertical={rows} />
          {rows ? (
            <>
              <XAxis type="number" hide domain={[0, "dataMax"]} />
              <YAxis
                type="category"
                dataKey="label"
                width={104}
                tick={tick}
                axisLine={false}
                tickLine={false}
              />
            </>
          ) : (
            <>
              <XAxis dataKey="label" tick={tick} axisLine={false} tickLine={false} />
              <YAxis hide domain={[0, "dataMax"]} />
            </>
          )}
          <Tooltip
            cursor={{ fill: "var(--muted)" }}
            isAnimationActive={false}
            content={({ active, payload }) => {
              const row = payload[0]?.payload as PriceChartProps["data"][number] | undefined;
              if (!active || !row) return null;
              return (
                <div className="rounded-xl border bg-popover px-3 py-2 text-sm text-popover-foreground shadow-lg">
                  <p className="font-semibold">
                    {formatMoney(Math.round(row.average), currency, lang)}
                  </p>
                  <p className="text-muted-foreground">{row.label}</p>
                  <p className="text-muted-foreground">
                    {t("market.samples")}: {row.samples}
                  </p>
                </div>
              );
            }}
          />
          <Bar
            dataKey="average"
            fill="var(--primary)"
            maxBarSize={22}
            radius={rows ? [0, 4, 4, 0] : [4, 4, 0, 0]}
            isAnimationActive={false}
          >
            <LabelList
              dataKey="average"
              position={rows ? "right" : "top"}
              formatter={short}
              fill="var(--foreground)"
              fontSize={12}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
