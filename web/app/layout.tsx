import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "EvalGate Scorecard",
  description: "Regression scorecard for EvalGate evaluation runs",
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <header className="site-header">
          <div className="site-header__inner">
            <Link className="brand" href="/">
              EvalGate
            </Link>
            <span className="site-header__tagline">RAG regression scorecard</span>
          </div>
        </header>
        <main className="page">{children}</main>
      </body>
    </html>
  );
}
