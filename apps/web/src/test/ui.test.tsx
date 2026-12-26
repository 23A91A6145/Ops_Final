import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TextInput } from "../components/ui";

describe("form primitives", () => {
  it("associates field errors with the input for assistive technology", () => {
    render(<TextInput label="Email" error="Enter a valid email" />);
    const input = screen.getByLabelText("Email");
    const error = screen.getByText("Enter a valid email");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAttribute("aria-describedby", error.id);
    expect(error.id).toBe(`${input.id}-error`);
  });

  it("associates hints when there is no error", () => {
    render(<TextInput label="Email" hint="Work address preferred" />);
    const input = screen.getByLabelText("Email");
    const hint = screen.getByText("Work address preferred");
    expect(input).not.toHaveAttribute("aria-invalid");
    expect(input).toHaveAttribute("aria-describedby", hint.id);
    expect(hint.id).toBe(`${input.id}-hint`);
  });
});
