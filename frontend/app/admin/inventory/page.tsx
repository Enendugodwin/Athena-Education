"use client";

import { Boxes, Plus, Search } from "lucide-react";
import * as React from "react";

import { Badge, Button, Card, CardBody, CardHeader, Dialog, DialogContent, EmptyState, ErrorState, Field, Input, LoadingBlock, PageHeader, Select, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { InventoryLine, ResourceItem } from "@/lib/types";
import { useResource } from "@/lib/useResource";

export default function InventoryPage() {
  const toast = useToast();
  const inventory = useResource<InventoryLine[]>(() => api("/inventory"));
  const resources = useResource<ResourceItem[]>(() => api("/resources"));
  const [editing, setEditing] = React.useState<InventoryLine | null>(null);
  const [openNew, setOpenNew] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [search, setSearch] = React.useState("");

  const rows = React.useMemo(() => {
    const list = inventory.data ?? [];
    if (!search.trim()) return list;
    const needle = search.toLowerCase();
    return list.filter((row) => (row.resource_name ?? "").toLowerCase().includes(needle));
  }, [inventory.data, search]);

  async function saveLine(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await api(`/inventory/${editing.id}`, {
        method: "PATCH",
        body: {
          quantity: Number(form.get("quantity")),
          needed_quantity: Number(form.get("needed_quantity")),
          condition: String(form.get("condition")),
          location: String(form.get("location") ?? ""),
          priority: Number(form.get("priority")),
          notes: String(form.get("notes") ?? ""),
        },
      });
      toast.success("Inventory updated");
      setEditing(null);
      inventory.reload();
    } catch (err) {
      toast.error("Could not update", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  async function addStock(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await api("/inventory", {
        method: "POST",
        body: {
          resource_id: String(form.get("resource_id")),
          quantity: Number(form.get("quantity")),
          needed_quantity: Number(form.get("needed_quantity")),
          condition: String(form.get("condition") ?? "good"),
          location: String(form.get("location") ?? ""),
          priority: Number(form.get("priority") ?? 2),
        },
      });
      toast.success("Stock line saved");
      setOpenNew(false);
      inventory.reload();
    } catch (err) {
      toast.error("Could not save", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Inventory"
        description="Accurate counts are what make redistribution possible. Update them after every stock check."
        actions={
          <Button onClick={() => setOpenNew(true)}>
            <Plus className="h-4 w-4" aria-hidden /> Add stock line
          </Button>
        }
      />

      <Card className="mb-5">
        <CardBody className="flex items-end gap-3">
          <div className="flex-1">
            <label htmlFor="inventory-search" className="mb-1 block text-sm font-medium">
              <Search className="mr-1 inline h-3.5 w-3.5" aria-hidden /> Find a resource
            </label>
            <Input
              id="inventory-search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Textbook, microscope, tablet…"
            />
          </div>
          <p className="text-sm text-muted">{rows.length} line(s)</p>
        </CardBody>
      </Card>

      {inventory.loading ? <Card><LoadingBlock label="Loading inventory" /></Card> : null}
      {inventory.error ? <ErrorState message={inventory.error} onRetry={inventory.reload} /> : null}

      {inventory.data && inventory.data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={<Boxes className="h-8 w-8" aria-hidden />}
              title="No stock recorded"
              description="Add the textbooks, equipment and devices your school holds, and the quantity it needs."
            />
          </CardBody>
        </Card>
      ) : null}

      {rows.length > 0 ? (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>Resource</Th>
                <Th>Held</Th>
                <Th>Needed</Th>
                <Th>Position</Th>
                <Th>Condition</Th>
                <Th>Priority</Th>
                <Th><span className="sr-only">Actions</span></Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const short = row.needed_quantity > row.quantity;
                return (
                  <tr key={row.id}>
                    <Td>
                      <p className="font-medium">{row.resource_name}</p>
                      <p className="text-xs text-muted">{row.category} · {row.location ?? "no location"}</p>
                    </Td>
                    <Td>{row.quantity}</Td>
                    <Td>{row.needed_quantity}</Td>
                    <Td>
                      {short ? (
                        <Badge tone="danger">short by {row.needed_quantity - row.quantity}</Badge>
                      ) : (
                        <Badge tone="success">covered</Badge>
                      )}
                    </Td>
                    <Td>{row.condition}</Td>
                    <Td>{row.priority}</Td>
                    <Td>
                      <button
                        type="button"
                        onClick={() => setEditing(row)}
                        className="text-sm font-medium text-brand-700 underline"
                      >
                        Update
                      </button>
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}

      <Dialog open={Boolean(editing)} onOpenChange={(value) => !value && setEditing(null)}>
        <DialogContent title={`Update ${editing?.resource_name ?? "stock"}`} description="Counts are used for matching and sustainability reporting.">
          {editing ? (
            <form onSubmit={saveLine} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Quantity held" htmlFor="edit-qty" required>
                  <Input id="edit-qty" name="quantity" type="number" min={0} defaultValue={editing.quantity} required />
                </Field>
                <Field label="Quantity needed" htmlFor="edit-need" required>
                  <Input id="edit-need" name="needed_quantity" type="number" min={0} defaultValue={editing.needed_quantity} required />
                </Field>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Condition" htmlFor="edit-condition">
                  <Select id="edit-condition" name="condition" defaultValue={editing.condition}>
                    <option value="new">New</option>
                    <option value="good">Good</option>
                    <option value="fair">Fair</option>
                    <option value="poor">Poor</option>
                  </Select>
                </Field>
                <Field label="Priority" htmlFor="edit-priority">
                  <Select id="edit-priority" name="priority" defaultValue={String(editing.priority)}>
                    <option value="1">1 — urgent</option>
                    <option value="2">2 — normal</option>
                    <option value="3">3 — low</option>
                  </Select>
                </Field>
              </div>
              <Field label="Location" htmlFor="edit-location">
                <Input id="edit-location" name="location" defaultValue={editing.location ?? ""} />
              </Field>
              <Field label="Notes" htmlFor="edit-notes">
                <Input id="edit-notes" name="notes" defaultValue={editing.notes ?? ""} />
              </Field>
              <div className="flex justify-end gap-2">
                <Button type="button" variant="secondary" onClick={() => setEditing(null)}>
                  Cancel
                </Button>
                <Button type="submit" loading={busy}>
                  Save
                </Button>
              </div>
            </form>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog open={openNew} onOpenChange={setOpenNew}>
        <DialogContent title="Add a stock line" description="Pick a catalogue resource and record what you hold.">
          <form onSubmit={addStock} className="space-y-4">
            <Field label="Resource" htmlFor="new-resource" required>
              <Select id="new-resource" name="resource_id" required defaultValue="">
                <option value="" disabled>
                  Choose a resource…
                </option>
                {(resources.data ?? []).map((resource) => (
                  <option key={resource.id} value={resource.id}>
                    {resource.name} ({resource.category})
                  </option>
                ))}
              </Select>
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Quantity held" htmlFor="new-qty" required>
                <Input id="new-qty" name="quantity" type="number" min={0} defaultValue={0} required />
              </Field>
              <Field label="Quantity needed" htmlFor="new-need" required>
                <Input id="new-need" name="needed_quantity" type="number" min={0} defaultValue={0} required />
              </Field>
            </div>
            <Field label="Location" htmlFor="new-location">
              <Input id="new-location" name="location" placeholder="Main store" />
            </Field>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setOpenNew(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={busy}>
                Save stock line
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
