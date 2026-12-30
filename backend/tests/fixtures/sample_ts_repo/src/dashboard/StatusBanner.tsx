import React from "react";
import { AuthService } from "@/auth";
import { formatLabel } from "../utils/format";

export function StatusBanner({ service }: { service: AuthService }) {
  const label = formatLabel(service.getStatus(null));
  return <div>{label}</div>;
}
