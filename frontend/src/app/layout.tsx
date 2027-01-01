import type { Metadata } from 'next';
import '@fontsource-variable/manrope';
import './globals.css';
import './study.css';

export const metadata: Metadata = {
  icons: { icon: "/studylm.svg" },
  title: 'StudyLM - Grounded Multi-Source Study Workspace',
  description: 'AI-assisted research, study, and citation-backed knowledge synthesis',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased min-h-screen bg-[#191C23] text-[#F3F4F6] selection:bg-[#8B83FF]/30 selection:text-[#F3F4F6]">
        {children}
      </body>
    </html>
  );
}
