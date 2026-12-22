import type { Metadata } from "next";
import { Inter, Inter_Tight, Instrument_Serif, JetBrains_Mono } from "next/font/google";
import { ClerkProvider } from "@clerk/nextjs";
import MetaPixel from "./_components/MetaPixel";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin", "cyrillic"],
  weight: ["400", "500", "600"],
});

const interTight = Inter_Tight({
  variable: "--font-inter-tight",
  subsets: ["latin", "cyrillic"],
  weight: ["500", "600", "700"],
});

// No Cyrillic subset, so the Mongolian italic words fall back to the system serif
const instrumentSerif = Instrument_Serif({
  variable: "--font-serif",
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-mono",
  subsets: ["latin", "cyrillic"],
  weight: ["400", "500"],
});

export const metadata: Metadata = {
  title: "Смарт Камер | Дэлгүүрийн ухаалаг камер",
  description:
    "Дэлгүүрийн AI камер: сэжигтэй үйлдэл, өмнө тэмдэглэсэн хүн, тавиур дээрх барааны үлдэгдлийг шууд мэдэгдэнэ.",
};

// Only the user menu's own items; the rest of Clerk's UI stays in English.
const CLERK_TEXT = { userButton: { action__manageAccount: "Бүртгэл", action__signOut: "Гарах" } };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="mn"
      className={`${inter.variable} ${interTight.variable} ${instrumentSerif.variable} ${jetbrainsMono.variable}`}
    >
      <body>
        <ClerkProvider localization={CLERK_TEXT}>{children}</ClerkProvider>
        <MetaPixel />
      </body>
    </html>
  );
}
