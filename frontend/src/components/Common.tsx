import React from "react";
import { motion } from "motion/react";
import { Check } from "lucide-react";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

export function CodeForgeMark({ size = 18 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <rect x="2.5" y="2.5" width="19" height="19" rx="5.5" stroke="#1D1D1F" strokeWidth="1.75" />
      <path
        d="M9.5 8.5L6.5 12L9.5 15.5M14.5 8.5L17.5 12L14.5 15.5"
        stroke="#0071E3"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

interface PipelineProps {
  stages: {
    key: string;
    label: string;
    detail: string;
    done: boolean;
  }[];
  activeIndex?: number;
}

export function AnimatedPipeline({ stages, activeIndex }: PipelineProps) {
  const doneCount = stages.filter((s) => s.done).length;
  const ratio = stages.length > 0 ? doneCount / stages.length : 0;

  return (
    <div>
      <div
        style={{
          height: 3,
          borderRadius: 999,
          background: "#E8E8ED",
          overflow: "hidden",
          marginBottom: 14,
        }}
      >
        <motion.div
          initial={{ scaleX: 0 }}
          animate={{ scaleX: ratio }}
          transition={{ duration: 0.55, ease: APPLE_EASE }}
          style={{
            height: "100%",
            width: "100%",
            transformOrigin: "left center",
            background: "#0071E3",
            borderRadius: 999,
          }}
        />
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(145px, 1fr))",
          gap: 10,
        }}
      >
        {stages.map((stage, idx) => {
          const isNext =
            activeIndex !== undefined
              ? idx === activeIndex
              : !stage.done && (idx === 0 || stages[idx - 1]?.done);
          return (
            <motion.div
              key={stage.key}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, delay: idx * 0.045, ease: APPLE_EASE }}
              style={{
                background: stage.done ? "#FFFFFF" : "#F5F5F7",
                border: stage.done
                  ? "1px solid #C3E6CE"
                  : isNext
                  ? "1px solid #0071E3"
                  : "1px solid #E8E8ED",
                borderRadius: 12,
                padding: "13px 14px",
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  fontSize: 11,
                  fontWeight: 600,
                  color: stage.done ? "#1B6E39" : isNext ? "#0071E3" : "#86868B",
                  letterSpacing: "0.04em",
                  textTransform: "uppercase",
                }}
              >
                <span>Step {idx + 1}</span>
                {stage.done ? (
                  <Check size={13} strokeWidth={2.4} />
                ) : (
                  <span
                    style={{
                      width: 6,
                      height: 6,
                      borderRadius: "50%",
                      background: isNext ? "#0071E3" : "#D2D2D7",
                    }}
                  />
                )}
              </div>
              <div
                style={{
                  fontSize: 14,
                  fontWeight: 600,
                  color: "#1D1D1F",
                  marginTop: 6,
                }}
              >
                {stage.label}
              </div>
              <div style={{ fontSize: 12, color: "#6E6E73", marginTop: 2 }}>{stage.detail}</div>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}

export function StatusPill({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: "neutral" | "accent" | "success" | "warning" | "error";
}) {
  const cls =
    tone === "neutral"
      ? "cf-pill"
      : `cf-pill cf-pill-${tone}`;
  return <span className={cls}>{label}</span>;
}

export function DifficultyPill({ level }: { level: string }) {
  const tone =
    level === "Beginner"
      ? "success"
      : level === "Intermediate"
      ? "accent"
      : "warning";
  return <StatusPill label={level} tone={tone} />;
}

export function RichInlineText({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <>
      {parts.map((part, idx) =>
        part.startsWith("`") && part.endsWith("`") && part.length > 2 ? (
          <code key={idx} className="cf-inline-code">
            {part.slice(1, -1)}
          </code>
        ) : (
          <React.Fragment key={idx}>{part}</React.Fragment>
        )
      )}
    </>
  );
}

export function SectionReveal({
  children,
  delay = 0,
  className,
  style,
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
  style?: React.CSSProperties;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.05 }}
      transition={{ duration: 0.42, delay, ease: APPLE_EASE }}
      className={className}
      style={style}
    >
      {children}
    </motion.div>
  );
}
