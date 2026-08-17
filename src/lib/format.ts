const tryFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "TRY",
  maximumFractionDigits: 0,
});

const compactTryFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "TRY",
  notation: "compact",
  maximumFractionDigits: 1,
});

const numberFormatter = new Intl.NumberFormat("en-US");

const dateFormatter = new Intl.DateTimeFormat("en-US", {
  year: "numeric",
  month: "short",
  day: "numeric",
});

const dateTimeFormatter = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatTry(value: number): string {
  return tryFormatter.format(value);
}

export function formatTryCompact(value: number): string {
  return compactTryFormatter.format(value);
}

export function formatNumber(value: number): string {
  return numberFormatter.format(value);
}

export function formatHectares(value: number): string {
  return `${numberFormatter.format(value)} ha`;
}

export function formatDate(iso: string): string {
  return dateFormatter.format(new Date(iso));
}

export function formatDateTime(iso: string): string {
  return dateTimeFormatter.format(new Date(iso));
}
