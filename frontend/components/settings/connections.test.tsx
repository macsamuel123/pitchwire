import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { MOCK_CONNECTIONS } from "@/lib/mocks/data";
import { renderWithConfig } from "@/lib/test-utils";
import { ConnectionCard } from "./connections";

describe("ConnectionCard", () => {
  it("M57-C4: a key typed but not saved is saved before it is tested", async () => {
    const order: string[] = [];
    const save = vi.spyOn(api.connections, "save").mockImplementation(async () => {
      order.push("save");
      return MOCK_CONNECTIONS;
    });
    vi.spyOn(api.connections, "test").mockImplementation(async () => {
      order.push("test");
      return { ok: true, message: "Connected." };
    });
    renderWithConfig(<ConnectionCard connection={MOCK_CONNECTIONS[0]} open />);
    fireEvent.change(screen.getByTestId("field-ANTHROPIC_API_KEY"), { target: { value: "sk-ant-new" } });
    const button = screen.getByTestId("connection-test");
    expect(button.textContent).toBe("Save and test");
    fireEvent.click(button);
    expect(await screen.findByText("Connected.")).toBeInTheDocument();
    expect(order).toEqual(["save", "test"]);
    expect(save).toHaveBeenCalledWith("anthropic", { ANTHROPIC_API_KEY: "sk-ant-new" });
  });

  it("M57-C4: with nothing typed, Test checks the saved key without saving", async () => {
    const save = vi.spyOn(api.connections, "save");
    vi.spyOn(api.connections, "test").mockResolvedValue({ ok: true, message: "Connected." });
    renderWithConfig(<ConnectionCard connection={MOCK_CONNECTIONS[0]} open />);
    fireEvent.click(screen.getByTestId("connection-test"));
    expect(await screen.findByText("Connected.")).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });
});
