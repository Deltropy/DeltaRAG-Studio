import { ORGANIZATION_NAME, PRODUCT_NAME } from "@/lib/brand";
import { cn } from "@/lib/utils";

interface BrandLogoProps {
  className?: string;
  alt?: string;
}

/**
 * Official DeltaRAG Studio product emblem (`/deltarag-logo.svg`).
 * Automatically inverts ink color (`#000` -> `#fff`) when dark theme is active.
 */
export function BrandLogo({ className, alt = PRODUCT_NAME }: BrandLogoProps) {
  return (
    <img
      src="/deltarag-logo.svg"
      alt={alt}
      draggable={false}
      className={cn(
        "select-none object-contain transition-[filter] duration-200 dark:invert",
        className,
      )}
    />
  );
}

interface OrganizationLogoProps {
  className?: string;
  alt?: string;
  decorative?: boolean;
}

/**
 * Official Deltropy organization mark (`/deltropy-logo.svg` & `/deltropy-logo-dark.svg`).
 * Uses dedicated light/dark SVGs so the signature Deltropy blue stays accurate in both themes.
 */
export function OrganizationLogo({
  className,
  alt = ORGANIZATION_NAME,
  decorative = false,
}: OrganizationLogoProps) {
  const label = decorative ? "" : alt;
  const shared = cn("select-none object-contain", className);
  return (
    <>
      <img
        src="/deltropy-logo.svg"
        alt={label}
        aria-hidden={decorative || undefined}
        draggable={false}
        className={cn(shared, "dark:hidden")}
      />
      <img
        src="/deltropy-logo-dark.svg"
        alt={label}
        aria-hidden={decorative || undefined}
        draggable={false}
        className={cn(shared, "hidden dark:block")}
      />
    </>
  );
}
