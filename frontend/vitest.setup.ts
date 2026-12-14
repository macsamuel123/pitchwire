import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Unmount rendered trees between tests (vitest runs without globals, so this is not automatic).
afterEach(() => cleanup());
