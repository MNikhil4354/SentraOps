export function SkeletonBlock({ className = "" }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`nexus-skeleton rounded-md ${className}`}
    />
  );
}

export function OverviewSkeleton() {
  return (
    <div className="space-y-6" aria-label="Loading overview metrics and charts" role="status">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, idx) => (
          <div
            key={idx}
            className="rounded-xl border border-[#27272a] bg-[#141416] p-5"
          >
            <div className="flex items-center justify-between">
              <SkeletonBlock className="h-3.5 w-28" />
              <SkeletonBlock className="h-7 w-7 rounded-md" />
            </div>
            <SkeletonBlock className="mt-4 h-7 w-36" />
            <SkeletonBlock className="mt-2.5 h-3 w-40" />
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {Array.from({ length: 2 }).map((_, idx) => (
          <div
            key={idx}
            className="rounded-xl border border-[#27272a] bg-[#141416] p-5"
          >
            <div className="mb-4 flex items-start justify-between gap-3">
              <div className="space-y-2">
                <SkeletonBlock className="h-4 w-56" />
                <SkeletonBlock className="h-3 w-44" />
              </div>
              <SkeletonBlock className="h-5 w-20 rounded-md" />
            </div>
            <SkeletonBlock className="h-64 w-full rounded-lg" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function InvestigationReportSkeleton() {
  return (
    <div className="space-y-5" aria-label="Loading investigation report" role="status">
      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <SkeletonBlock className="h-5 w-28" />
            <SkeletonBlock className="h-5 w-40" />
          </div>
          <SkeletonBlock className="h-4 w-32" />
        </div>
        <SkeletonBlock className="h-6 w-3/4" />
        <SkeletonBlock className="mt-3 h-4 w-full" />
        <SkeletonBlock className="mt-2 h-4 w-5/6" />
        <SkeletonBlock className="mt-4 h-10 w-full rounded-lg" />
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, idx) => (
          <div
            key={idx}
            className="rounded-xl border border-[#27272a] bg-[#141416] p-4"
          >
            <SkeletonBlock className="h-3 w-24" />
            <SkeletonBlock className="mt-2.5 h-6 w-32" />
            <SkeletonBlock className="mt-2 h-3 w-20" />
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <SkeletonBlock className="mb-4 h-4 w-48" />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
          {Array.from({ length: 5 }).map((_, idx) => (
            <SkeletonBlock key={idx} className="h-20 w-full rounded-lg" />
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-[#27272a] bg-[#141416] p-5">
        <SkeletonBlock className="mb-3 h-4 w-52" />
        <div className="space-y-3">
          <SkeletonBlock className="h-24 w-full rounded-lg" />
          <SkeletonBlock className="h-24 w-full rounded-lg" />
        </div>
      </div>
    </div>
  );
}

export function PredictiveRiskSkeleton() {
  return (
    <div className="space-y-5" aria-label="Loading predictive risk model" role="status">
      <div className="rounded-xl border border-[#27272a] bg-[#141416] px-5 py-3.5">
        <div className="flex items-center justify-between">
          <SkeletonBlock className="h-5 w-64" />
          <SkeletonBlock className="h-8 w-32 rounded-lg" />
        </div>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, idx) => (
          <div
            key={idx}
            className="rounded-xl border border-[#27272a] bg-[#141416] p-5"
          >
            <SkeletonBlock className="h-3.5 w-32" />
            <SkeletonBlock className="mt-3 h-7 w-24" />
            <SkeletonBlock className="mt-2 h-3 w-28" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SkeletonBlock className="h-80 w-full rounded-xl" />
        <SkeletonBlock className="h-80 w-full rounded-xl" />
      </div>
    </div>
  );
}
