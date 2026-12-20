import { render, screen } from "@testing-library/react";

import App from "@/App";
import { Button } from "@/components/ui/button";

describe("App shell", () => {
  it("renders the brand heading", () => {
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Suuqa Xoolaha");
  });
});

describe("Button", () => {
  it("meets the 44px touch-target rule via min-h-11", () => {
    render(<Button>ok</Button>);
    expect(screen.getByRole("button", { name: "ok" })).toHaveClass("min-h-11");
  });
});
