import { QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import { useState } from "react";
import { createBrowserRouter, RouterProvider } from "react-router-dom";

import { createQueryClient } from "@/api/queryClient";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { LanguageProvider } from "@/i18n/LanguageProvider";
import { routes } from "@/routes/routes";

const router = createBrowserRouter(routes);

export default function App() {
  const [queryClient] = useState(createQueryClient);
  return (
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem storageKey="xm-theme">
      <QueryClientProvider client={queryClient}>
        <LanguageProvider>
          <AuthProvider>
            <RouterProvider router={router} />
          </AuthProvider>
        </LanguageProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
