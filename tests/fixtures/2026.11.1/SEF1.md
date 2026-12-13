# SEF1 — Resource study guide

> Reviewed resource guidance · [Canonical OEE course](https://github.com/0xbuffdev/open-engineering-education/blob/f2afed3e36f6ae0495e2b44a8d9337661defeda1/curriculum/SEF/SEF1.md)

This is a non-normative study aid. OEE defines the required outcomes, assessments, and labs. No book purchase is required. Check verification labels before following chapter references.

**Curriculum release:** 2026.11.1

**Manifest SHA-256:** 57441494eb69c2ff9cb3f6029c8adc3c6a56f8c6ecabc43196c9b686e5959a6c

**Map status:** Reviewed

## Module 1 — Bits and Representation

**Coverage:** Partial

**Outstanding:** No independently verified complete account of the teaching model, integrated-circuit history or address-versus-value distinction. Actual OEE eight-bit interpretations and AS1 evidence must come from the canonical course.

- **R95 — Computer History Museum — Timeline of Computer History** — Topics “1947: Invention of the Point-Contact Transistor”, “1949: EDSAC completed”.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Historical context for physical switching and stored programs; not a complete account of modern hardware.
  - OEE lesson: 1 — **From Bits to Computers** — Introduce the machine-building purpose, a short history from switching devices and stored-program computers to transistors and integrated circuits, and examples of where the same underlying computing model appears today. Distinguish a teaching model from a physical computer without suggesting they are identical.
  - Access: Free — [Official source](https://www.computerhistory.org/timeline/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R95.json)

- **R92 — All About Circuits — Digital Circuits textbook** — Sections “Digital Signals and Gates”, “Logic Signal Voltage Levels”.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: High/low abstraction and technology-specific voltage levels; no physical electronics purchase required.
  - OEE lesson: 2 — **Physical Signals and Logical States** — Explain how an agreed high/low convention represents logical states; distinguish abstract 0/1 values from real voltage ranges, thresholds, noise, and switching delays without requiring transistor-level circuit design.
  - Access: Free — [Official source](https://www.allaboutcircuits.com/textbook/digital/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R92.json)

- **R91 — Computer Science Field Guide — Data Representation** — Sections “Numbers”.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Bit and byte representations; use OEE's fixed eight-bit width.
  - OEE lesson: 3 — **Bits and Bytes** — Reason about individual bits, ordered bit patterns, eight-bit bytes, and the 256 possible eight-bit patterns.
  - Access: Free — [Official source](https://www.csfieldguide.org.nz/en/chapters/data-representation/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R91.json)

- **R92 — All About Circuits — Digital Circuits textbook** — Chapter 1.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Binary, decimal and hexadecimal notation; interpret the stored byte under the selected convention.
  - OEE lesson: 4 — **Number Representations** — Convert selected unsigned values between binary, decimal, and hexadecimal; distinguish the stored pattern from a signed or unsigned interpretation.
  - Access: Free — [Official source](https://www.allaboutcircuits.com/textbook/digital/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R92.json)

- **R91 — Computer Science Field Guide — Data Representation** — Sections “Text”.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Character encodings and byte sequences; a character need not equal one byte.
  - OEE lesson: 5 — **Codes and Meaning** — Explain how the same byte pattern has different meanings under number and character encodings, and why a character is not necessarily one byte in every encoding.
  - Access: Free — [Official source](https://www.csfieldguide.org.nz/en/chapters/data-representation/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R91.json)

## Module 2 — Logic Gates

**Coverage:** Partial

**Outstanding:** External gate demonstrations and supplied tests do not establish independently derived complete truth tables, learner wiring or AS1 evidence. OEE determines the required circuit artifacts.

- **R92 — All About Circuits — Digital Circuits textbook** — Chapters 3, 7.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Gate behavior and Boolean algebra.
  - OEE lesson: 1 — **Boolean Logic** — Predict a gate's output from inputs using a truth table.
  - Access: Free — [Official source](https://www.allaboutcircuits.com/textbook/digital/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R92.json)

- **R89 — Nand to Tetris — Official Projects** — Project 1.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: NAND-derived gates as conceptual and practical background. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 2 — **NAND Construction** — Derive NOT and AND from NAND operations.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 1.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Combined Boolean gates and intermediate signals. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 3 — **Combining Gates** — Construct OR and XOR and explain intermediate signals.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R92 — All About Circuits — Digital Circuits textbook** — Chapter 7.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Composed Boolean expressions and combinational logic.
  - OEE lesson: 4 — **Combinational Circuits** — Trace a composed circuit's signal values from its present inputs, label intermediate wires, and distinguish an ideal combinational path from a component that retains state. Represent the circuit in a diagram or simulator.
  - Access: Free — [Official source](https://www.allaboutcircuits.com/textbook/digital/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R92.json)

- **R89 — Nand to Tetris — Official Projects** — Project 1.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Illustrates circuit verification; derive independent expected results rather than reuse supplied answers. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 5 — **Circuit Verification** — Compare all Boolean input combinations with independently derived expectations.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R93 — Logisim-evolution — digital logic simulator** — Topics “Signal inspection”.
  - Role: Practice · Mapping verification: Verified
  - Study purpose: Optional tool for inspecting connections and observed values; not a grader. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed.
  - OEE lesson: 5 — **Circuit Verification** — Compare all Boolean input combinations with independently derived expectations.
  - Access: Free — [Official source](https://github.com/logisim-evolution/logisim-evolution)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R93.json)

## Module 3 — Registers and Memory

**Coverage:** Partial

**Outstanding:** No complete external reference for OEE's four eight-bit cells, defined clock edge/reset, exclusive bus ownership or independent AS2 traces. Hack registers are sixteen-bit; its RAM8 has eight registers. Use OEE for exact behavior.

- **R89 — Nand to Tetris — Official Projects** — Project 3.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Sequential logic and retained state; adapt to OEE's explicit clock/write rules. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 1 — **Clocked Storage** — Contrast an immediate combinational result with retained state; explain how a defined clock edge and write enable control when a storage element commits a new value, and why other input changes must not silently overwrite it.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 3.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Register and enable concepts; do not substitute sixteen-bit Hack storage. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 2 — **Registers and Enables** — Predict an eight-bit register's value across active clock edges.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R93 — Logisim-evolution — digital logic simulator** — Topics “Signal inspection”.
  - Role: Practice · Mapping verification: Verified
  - Study purpose: Optional inspection tool for the OEE bus investigation; the course, not the tool, defines contention. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed.
  - OEE lesson: 3 — **Bus Selection** — Select one data source and explain contention when drivers conflict.
  - Access: Free — [Official source](https://github.com/logisim-evolution/logisim-evolution)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R93.json)

- **R89 — Nand to Tetris — Official Projects** — Project 3.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Addressed memory concept only; OEE defines four cells and independent reads/writes. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 4 — **Addressable Memory** — Build a small four-cell eight-bit memory using an address selector, a selected read path, and gated writes. Trace distinct initialized values, a disabled write, and a read that does not alter another cell; state the model's reset-value convention rather than assuming physical RAM always starts at zero.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

## Module 4 — Arithmetic and ALU

**Coverage:** Partial

**Outstanding:** The Hack ALU selectors, width and status behavior differ. External resources do not establish modulo-256 traces, selected-result zero logic or independently justified AS2 checks.

- **R92 — All About Circuits — Digital Circuits textbook** — Chapters 2, 7.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Binary arithmetic and Boolean operations as background; the cited chapters do not establish OEE fixed-width shifts or exact behavior.
  - OEE lesson: 1 — **Bitwise Operations** — Apply NOT, AND, OR, XOR, and shifting to fixed-width patterns.
  - Access: Free — [Official source](https://www.allaboutcircuits.com/textbook/digital/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R92.json)

- **R89 — Nand to Tetris — Official Projects** — Project 2.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Half-adder and full-adder sum/carry concepts. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 2 — **Single-Bit Adders and Carry** — Derive and verify half-adder and full-adder sum/carry behavior from Boolean gates; use carry-in and carry-out cases to expose incorrect wiring.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 2.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Adder-chain concept; adapt sixteen-bit addition to eight-bit modulo-256 behavior. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 3 — **Eight-Bit Addition** — Connect one-bit adder stages into an eight-bit carry chain; trace carries across several bit positions and explain why discarding the final carry produces modulo-256 unsigned results.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 2.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: ALU structure; use OEE's selector and permitted operations. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 4 — **ALU Selection** — Combine arithmetic and AND/OR/XOR paths through an explicit result selector; predict its output for each selector setting and identify an incorrect selection.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 2.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Status output concept; OEE requires the selected result's zero signal. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 5 — **Zero Detection** — Derive the zero signal from all bits of the selected eight-bit result, not from unselected inputs or an earlier computation.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R93 — Logisim-evolution — digital logic simulator** — Topics “Signal inspection”.
  - Role: Practice · Mapping verification: Verified
  - Study purpose: Inspect carry or selector signals; use independent expectations. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed.
  - OEE lesson: 6 — **ALU Debugging** — Compare an independent arithmetic/logic oracle with observed signals to isolate a carry, selector, or zero-detection fault.
  - Access: Free — [Official source](https://github.com/logisim-evolution/logisim-evolution)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R93.json)

## Module 5 — Processor Execution

**Coverage:** Partial

**Outstanding:** No external project implements OEE's two-byte fetch/decode, even PC, complete next-state commit or atomic fault semantics. Clock/control and execution investigations require the original course model.

- **R89 — Nand to Tetris — Official Projects** — Project 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Compare processor component roles; Hack's datapath is different. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 1 — **Processor Datapath** — Identify the roles of the PC, instruction decoder, accumulator, ALU, flag, and memory.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Control and state updates as background only; do not assume Hack timing matches OEE. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 2 — **Clock and Control** — Relate decoded control, enabled state updates, and next-state selection; distinguish the educational model's atomic instruction transition from propagation and clock timing in a real circuit.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Concept of fetching instructions; OEE defines two-byte encoding. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 3 — **Fetch and Decode** — Trace a two-byte instruction from program memory to its operand.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Concept of instruction execution; no claim of OEE atomic transition equivalence. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 4 — **Execute and Commit** — Calculate the complete next PC, accumulator, flag, memory and device state before committing one instruction; explain why a simulated fault must not partially update that state.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

## Module 6 — Instructions and Programs

**Coverage:** Partial

**Outstanding:** All opcode, operand, alignment, RAM/device address, taken/untaken JZ and fault behavior is source-only. No checked external resource implements invalid-instruction lesson 6.6; canonical OEE bytes and state traces are required.

- **R89 — Nand to Tetris — Official Projects** — Project 4.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Instruction encoding concept; not OEE assembler syntax. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 1 — **Instruction Encoding** — Distinguish opcodes, operands, and even-aligned instruction addresses.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 4.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Data movement concept; use OEE's permitted locations. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 2 — **Data Movement** — Trace immediate loads, RAM reads, and permitted memory writes.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 4.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Arithmetic instruction concept; OEE defines ADDI, ANDI and Z. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 3 — **Arithmetic Instructions** — Predict accumulator and zero-flag changes after ADDI and ANDI.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 4.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Branching concept; OEE defines taken versus untaken validation. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 4 — **Branches and Flags** — Compare JMP, taken JZ, and untaken JZ execution; distinguish validating a branch destination when the branch is taken from simply advancing past an unused operand.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 4.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Instruction tracing practice; use the exact OEE encoding and machine state. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 5 — **Program Tracing** — Hand-assemble and trace short programs instruction by instruction.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

## Module 7 — Devices and Boot

**Coverage:** Partial

**Outstanding:** No external resource establishes OEE's exact display/keyboard latch semantics or program-image initialization. The teaching machine has no interrupts or OS. Boot and storage examples are real-system background, not required extensions.

- **R89 — Nand to Tetris — Official Projects** — Project 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Memory-mapped device concept; not OEE's 0xF0/0xF1 latches. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 1 — **Memory-Mapped I/O** — Explain why some addresses interact with devices rather than RAM.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Project 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Keyboard and display examples; follow the OEE direction and initialization rules. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 2 — **Input and Output** — Trace keyboard-input and display-output latch behavior.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R96 — The Open Book Project — Input-Output Interface and Modes of Transfer** — Sections “20.5 The three modes of transfer”, “20.6 Programmed I/O”, “20.7 Interrupt-initiated I/O”.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Conceptual comparison of polling and interrupts; OEE implements no interrupts.
  - OEE lesson: 3 — **Polling and Interrupts** — Distinguish two device-notification approaches without assuming they exist in the reference machine.
  - Access: Free — [Official source](https://open-book-project.github.io/courses/csa_course/io-interface-and-modes-of-transfer.html)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R96.json)

- **B4 — Operating Systems: Three Easy Pieces** — Chapters 36, 39, 40.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Persistent storage and file-system context; deeper than the required teaching model.
  - OEE lesson: 4 — **Storage and Files** — Relate persistent bytes, storage devices, and file-system abstractions.
  - Access: Free — [Official source](https://pages.cs.wisc.edu/~remzi/OSTEP/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/books/B4.json)

- **R94 — Microsoft Learn — Windows startup phases** — Topics “PreBoot”, “Windows Boot Manager”, “Windows OS Loader”, “Windows NT OS Kernel”.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Windows-specific example; distinguish real boot stages from OEE image initialization.
  - OEE lesson: 5 — **Firmware and Boot** — Distinguish program-image initialization from firmware, bootloader, and OS startup.
  - Access: Free — [Official source](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R94.json)

- **B4 — Operating Systems: Three Easy Pieces** — Chapter 2.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Operating-system context; not an OS running on the reference machine.
  - OEE lesson: 6 — **Hardware and Software** — Separate CPU/device responsibilities from programs, drivers, and operating systems.
  - Access: Free — [Official source](https://pages.cs.wisc.edu/~remzi/OSTEP/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/books/B4.json)

## Module 8 — Computer System Integration

**Coverage:** Partial

**Outstanding:** No identified external project supplies OEE's exact end-to-end program bytes, PC/A/Z, fault and device trace or AS3 defense. Model boundaries and all required integration evidence must be drawn from the canonical course.

- **R89 — Nand to Tetris — Official Projects** — Project 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Conceptual component integration; compare with OEE's distinct architecture. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 1 — **System Connections** — Link gates, registers, ALU, memory, control, and device latches in an inspectable diagram.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R89 — Nand to Tetris — Official Projects** — Projects 4, 5.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Program-to-output concept; OEE defines the actual state sequence. Read the linked project as optional background; do not publish its project solutions.
  - OEE lesson: 2 — **Program-to-Output Trace** — Follow initialized instruction bytes through state transitions to a device result.
  - Access: Free — [Official source](https://www.nand2tetris.org/course)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R89.json)

- **R93 — Logisim-evolution — digital logic simulator** — Topics “Signal inspection”.
  - Role: Practice · Mapping verification: Verified
  - Study purpose: Optional inspection of circuit faults; not an instruction-set fault oracle. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed.
  - OEE lesson: 3 — **Fault Diagnosis** — Distinguish wrong bit order, arithmetic errors, invalid branches, and unavailable devices.
  - Access: Free — [Official source](https://github.com/logisim-evolution/logisim-evolution)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/online/R93.json)

- **B4 — Operating Systems: Three Easy Pieces** — Chapters 2, 36.
  - Role: Reference · Mapping verification: Verified
  - Study purpose: Contrast real OS and I/O responsibilities with the simplified teaching model.
  - OEE lesson: 4 — **Model Boundaries** — Defend what the simplified machine explains and what real systems additionally require.
  - Access: Free — [Official source](https://pages.cs.wisc.edu/~remzi/OSTEP/)
  - [Catalogue record](https://github.com/0xbuffdev/oee-workspace/blob/main/resources/catalog/books/B4.json)

## How to use this guide

Read the canonical OEE module and lesson requirements first. Use these references as supporting explanations and practice, not substitutes for OEE labs or assessment evidence.

A **Partial** module still needs editorial research. A **Review needed** reference may have unconfirmed section titles or edition-specific numbering. Do not assume that a paid book is essential or that an optional project satisfies a required OEE lab.

When using this guide in a personal workspace, record your actual reading, editions and substitutions in the resources.md log. This guide is a versioned snapshot, not a progress log.
