export function predictStressLevel({ heart_rate, sleep_hours }) {
  const hr = Number(heart_rate);
  const sleep = Number(sleep_hours);

  if (Number.isFinite(hr) && Number.isFinite(sleep) && hr > 100 && sleep < 5) {
    return { stress_level: "HIGH" };
  }
  if (Number.isFinite(hr) && hr > 85) {
    return { stress_level: "MEDIUM" };
  }
  return { stress_level: "LOW" };
}

