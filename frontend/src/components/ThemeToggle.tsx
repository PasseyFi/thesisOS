import { Moon, Sun } from "lucide-react";

interface ThemeToggleProps {
  dark: boolean;
  onToggle: () => void;
}

export function ThemeToggle({ dark, onToggle }: ThemeToggleProps) {
  return (
    <button
      type="button"
      className="rounded-md p-1.5 text-muted hover:bg-hover hover:text-ink"
      aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
      title={dark ? "Light theme" : "Dark theme"}
      onClick={onToggle}
    >
      {dark ? <Sun size={14} /> : <Moon size={14} />}
    </button>
  );
}

export function readStoredDark(): boolean {
  try {
    return localStorage.getItem("thesisos-theme") === "dark";
  } catch {
    return false;
  }
}

export function applyTheme(dark: boolean): void {
  document.documentElement.classList.toggle("dark", dark);
  try {
    localStorage.setItem("thesisos-theme", dark ? "dark" : "light");
  } catch {
    // Ignore private-mode storage failures; the in-memory toggle still works.
  }
}
