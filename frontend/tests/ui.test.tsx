import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Alert, Badge, Button, Field, Input, Progress } from "@/components/ui";
import { Switch } from "@/components/ui/controls";

describe("Button", () => {
  it("renders an accessible button and reports busy state", () => {
    render(
      <Button loading>Save</Button>,
    );
    const button = screen.getByRole("button", { name: /save/i });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
  });

  it("fires onClick when enabled", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Run</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Run" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });
});

describe("Field", () => {
  it("associates the label with the input", () => {
    render(
      <Field label="Email address" htmlFor="email" hint="We never share this">
        <Input id="email" />
      </Field>,
    );
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
    expect(screen.getByText("We never share this")).toBeInTheDocument();
  });

  it("announces validation errors", () => {
    render(
      <Field label="Password" htmlFor="password" error="Password is required">
        <Input id="password" aria-invalid />
      </Field>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Password is required");
  });
});

describe("Switch", () => {
  it("is operable by keyboard and exposes its state", async () => {
    const onChange = vi.fn();
    render(<Switch label="High contrast" checked={false} onCheckedChange={onChange} />);
    const control = screen.getByRole("switch", { name: "High contrast" });
    expect(control).toHaveAttribute("aria-checked", "false");
    control.focus();
    await userEvent.keyboard(" ");
    expect(onChange).toHaveBeenCalledWith(true);
  });
});

describe("Progress", () => {
  it("exposes a bounded progressbar to assistive technology", () => {
    render(<Progress value={140} label="Mastery" />);
    const bar = screen.getByRole("progressbar", { name: "Mastery" });
    expect(bar).toHaveAttribute("aria-valuenow", "100");
    expect(bar).toHaveAttribute("aria-valuemin", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
  });
});

describe("Alert", () => {
  it("uses an alert role for failures and a status role otherwise", () => {
    const { rerender } = render(<Alert tone="danger" title="Upload failed" />);
    expect(screen.getByRole("alert")).toHaveTextContent("Upload failed");
    rerender(<Alert tone="info" title="Heads up" />);
    expect(screen.getByRole("status")).toHaveTextContent("Heads up");
  });
});

describe("Badge", () => {
  it("renders its content", () => {
    render(<Badge tone="success">published</Badge>);
    expect(screen.getByText("published")).toBeInTheDocument();
  });
});

