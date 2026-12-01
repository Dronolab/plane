/**
 * Dronolab: public, read-only onboarding guide.
 */

import { Outlet } from "react-router";
import type { Route } from "./+types/layout";

export default function OnboardingGuideLayout() {
  return <Outlet />;
}

export const meta: Route.MetaFunction = () => [
  { title: "Onboarding guide - Dronolab" },
  { name: "robots", content: "noindex, nofollow" },
];
