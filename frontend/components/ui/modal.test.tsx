import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Modal } from "./modal";

describe("Modal", () => {
  it("M57-C6: Escape closes it", () => {
    const onClose = vi.fn();
    render(
      <Modal open onClose={onClose} label="Add lead">
        <p>body</p>
      </Modal>,
    );
    expect(screen.getByRole("dialog", { name: "Add lead" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
