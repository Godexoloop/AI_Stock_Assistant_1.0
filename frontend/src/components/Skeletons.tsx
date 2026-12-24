export function AnalysisSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading analysis">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((idx) => (
          <div
            key={idx}
            className="h-28 rounded-xl border border-[#242a38] bg-[#11141b] p-5"
          >
            <div className="skeleton mb-3 h-3 w-24 rounded" />
            <div className="skeleton mb-2 h-7 w-32 rounded" />
            <div className="skeleton h-3 w-20 rounded" />
          </div>
        ))}
      </div>
      <div className="rounded-xl border border-[#242a38] bg-[#11141b] p-5">
        <div className="skeleton mb-4 h-4 w-48 rounded" />
        <div className="skeleton h-72 w-full rounded-lg" />
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="skeleton h-44 rounded-xl border border-[#242a38]" />
        <div className="skeleton h-44 rounded-xl border border-[#242a38]" />
      </div>
    </div>
  )
}

export function BacktestSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading backtest">
      <div className="skeleton h-72 rounded-xl border border-[#242a38]" />
      <div className="skeleton h-48 rounded-xl border border-[#242a38]" />
      <div className="skeleton h-64 rounded-xl border border-[#242a38]" />
    </div>
  )
}
