import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { WorkspaceGate } from "@/components/layout/workspace-gate";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "VC-OS | AI-Native VC Operating System",
  description: "End-to-end AI-powered venture capital operating system",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={inter.className}>
        <Providers>
          <div className="flex h-screen overflow-hidden">
            <Sidebar />
            <div className="flex flex-1 flex-col overflow-hidden">
              <Header />
              <main className="flex-1 overflow-y-auto p-6"><WorkspaceGate>{children}</WorkspaceGate></main>
            </div>
          </div>
        </Providers>
      </body>
    </html>
  );
}
