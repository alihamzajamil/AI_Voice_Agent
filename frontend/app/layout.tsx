import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Local Voice",
  description: "A voice assistant that runs on your Mac.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>{children}</body>
    </html>
  );
}
