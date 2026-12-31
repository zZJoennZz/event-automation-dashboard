import type { Config } from "tailwindcss";
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {extend:{colors:{background:"hsl(var(--background))",foreground:"hsl(var(--foreground))",card:"hsl(var(--card))",primary:"hsl(var(--primary))","primary-foreground":"hsl(var(--primary-foreground))",muted:"hsl(var(--muted))","muted-foreground":"hsl(var(--muted-foreground))",border:"hsl(var(--border))",ring:"hsl(var(--ring))"},borderRadius:{lg:"var(--radius)",md:"calc(var(--radius) - 2px)"},fontFamily:{sans:["Arial","Helvetica","sans-serif"]}}},plugins:[]
} satisfies Config;
