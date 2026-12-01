import type { Metadata } from "next";
import SpaceWeatherDashboard from "../../../components/astroguard/space-weather-dashboard";

export const metadata: Metadata = {
  title: "Space Weather | AstroGuard",
  description:
    "NOAA space-weather observations and alerts in AstroGuard.",
};

export default function SpaceWeatherPage() {
  return <SpaceWeatherDashboard />;
}