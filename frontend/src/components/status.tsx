import { Badge } from "@/components/ui";
import { titleCase } from "@/lib/format";

const TONE: Record<string, "green" | "amber" | "red" | "blue" | "slate"> = {
  confirmed: "green", paid: "green", delivered: "green", approved: "green", completed: "green", operational: "green", passed: "green", resolved: "green", active: "green", good: "green",
  draft: "slate", planned: "slate", scheduled: "slate", cancelled: "slate", retired: "slate", dismissed: "slate", open: "amber",
  partially_paid: "amber", unpaid: "amber", running: "blue", in_progress: "blue", dispatched: "blue", investigating: "blue", under_maintenance: "amber", awaiting_qc: "amber", pending: "amber",
  failed: "red", rejected: "red", broken_down: "red", damaged: "red", overdue: "red",
};

export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={TONE[status] ?? "slate"}>{titleCase(status)}</Badge>;
}
