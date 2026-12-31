import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata={title:"Experience Studio | Events & Marketing",description:"Multi-brand event planning and approval workspace"};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>;}
