# SEF1 resource activation review

This historical review covers November only. The [December proposal](SEF1-2026.12.1-REVIEW.md) has its own review.

**Decision:** proposed for independent maintainer review in the activation PR. The review preparer also prepared the draft mapping; do not treat this record as independent acceptance. Before merge, a separate reviewer must accept or correct the exact proposed map, including the access limitations below. No activation on main is authorized by preparing this branch.

## Source and access evidence

Source: maintainer-supplied verified export for release `2026.11.1`, manifest `57441494eb69c2ff9cb3f6029c8adc3c6a56f8c6ecabc43196c9b686e5959a6c`, course `87f557cac53f6d3aebfe0c808858b620acae7b3a8d50ea5ea468a0e2c2b953bb`. The previous checkpoint validated all 41 lesson locators and the required outcome/assessment references. Public source pages rechecked on 2026-12-02. Recommendations are links and original descriptions, not redistributed text, diagrams, source files or solutions. Actual assistive-technology, low-bandwidth and offline access remain untested; the OEE source remains available independently of these resources.

- **R95:** [Transistor](https://www.computerhistory.org/siliconengine/invention-of-the-point-contact-transistor/) and [EDSAC](https://www.computerhistory.org/timeline/1949/): public museum history, link only; no copying photographs.
- **R92:** [Digital Circuits](https://www.allaboutcircuits.com/textbook/digital/), chapters 1, 2, 3, 7; [signals](https://www.allaboutcircuits.com/textbook/digital/chpt-3/digital-signals-gates/) and [levels](https://www.allaboutcircuits.com/textbook/digital/chpt-3/logic-signal-voltage-levels/). Public HTML; diagrams and examples may require visual interpretation; link only.
- **R91:** [Numbers](https://www.csfieldguide.org.nz/en/chapters/data-representation/numbers/) and [Text](https://www.csfieldguide.org.nz/en/chapters/data-representation/text/): free introductory HTML; some interactives need browser support. Use the textual sections; link only.
- **R89:** Official [1](https://www.nand2tetris.org/project01), [2](https://www.nand2tetris.org/project02), [3](https://www.nand2tetris.org/project03), [4](https://www.nand2tetris.org/project04), [5](https://www.nand2tetris.org/project05). Public project descriptions; HDL/simulator and earlier projects are prerequisites for completing Hack projects, not OEE prerequisites. [License and solution restrictions](https://www.nand2tetris.org/license): CC BY-NC-SA 3.0; link only, no copied assets or public solutions.
- **R93:** [Logisim-evolution README](https://github.com/logisim-evolution/logisim-evolution): free desktop simulator; Java 21+ for JAR, packaged runtimes available. Maintainer documents keyboard navigation and display scaling; actual accessible operation not tested here. Link only, no bundled binaries.
- **R96:** [Chapter 20](https://open-book-project.github.io/courses/csa_course/io-interface-and-modes-of-transfer.html): sections 20.5–20.7 describe polling versus interrupts. Public HTML; use text, not supplied solutions. Link only.
- **R94:** [Windows startup phases](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting): publicly readable phase table; vendor-specific, account prompts may vary. Link only.
- **B4:** [OSTEP v1.10 author-hosted chapter index](https://pages.cs.wisc.edu/~remzi/OSTEP/): chapters 2, 36, 39, 40 freely available as PDFs. Introductory OS background only, not required textbook study; PDF accessibility not tested. Link only.

Paid B1/B46 remain excluded pending lawful chapter-text review; B7 is not necessary because free project descriptions are available. B3 remains edition-uncertain. No purchase is required. No independent learner assessment or pilot is claimed.

## Proposed dispositions

Every retained reference has a release-scoped lesson locator and limited purpose. The review is of optional relevance, not proof that a reference covers an entire lesson or assessment. The proposed starting route is the free historical, signal and representation pages in module 1.

| Lesson | Resource and locator | Proposed disposition and limits |
| --- | --- | --- |
| 1.1 | R95: Topics “1947: Invention of the Point-Contact Transistor”, “1949: EDSAC completed” | Retain as optional. Historical context for physical switching and stored programs; not a complete account of modern hardware. |
| 1.2 | R92: Sections “Digital Signals and Gates”, “Logic Signal Voltage Levels” | Retain as optional. High/low abstraction and technology-specific voltage levels; no physical electronics purchase required. |
| 1.3 | R91: Sections “Numbers” | Retain as optional. Bit and byte representations; use OEE's fixed eight-bit width. |
| 1.4 | R92: Chapter 1 | Retain as optional. Binary, decimal and hexadecimal notation; interpret the stored byte under the selected convention. |
| 1.5 | R91: Sections “Text” | Retain as optional. Character encodings and byte sequences; a character need not equal one byte. |
| 2.1 | R92: Chapters 3, 7 | Retain as optional. Gate behavior and Boolean algebra. |
| 2.2 | R89: Project 1 | Retain as optional. NAND-derived gates as conceptual and practical background. Read the linked project as optional background; do not publish its project solutions. |
| 2.3 | R89: Project 1 | Retain as optional. Combined Boolean gates and intermediate signals. Read the linked project as optional background; do not publish its project solutions. |
| 2.4 | R92: Chapter 7 | Retain as optional. Composed Boolean expressions and combinational logic. |
| 2.5 | R89: Project 1 | Retain as optional. Illustrates circuit verification; derive independent expected results rather than reuse supplied answers. Read the linked project as optional background; do not publish its project solutions. |
| 2.5 | R93: Topics “Signal inspection” | Retain as optional. Optional tool for inspecting connections and observed values; not a grader. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed. |
| 3.1 | R89: Project 3 | Retain as optional. Sequential logic and retained state; adapt to OEE's explicit clock/write rules. Read the linked project as optional background; do not publish its project solutions. |
| 3.2 | R89: Project 3 | Retain as optional. Register and enable concepts; do not substitute sixteen-bit Hack storage. Read the linked project as optional background; do not publish its project solutions. |
| 3.3 | R93: Topics “Signal inspection” | Retain as optional. Optional inspection tool for the OEE bus investigation; the course, not the tool, defines contention. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed. |
| 3.4 | R89: Project 3 | Retain as optional. Addressed memory concept only; OEE defines four cells and independent reads/writes. Read the linked project as optional background; do not publish its project solutions. |
| 4.1 | R92: Chapters 2, 7 | Retain as optional. Binary arithmetic and Boolean operations as background; the cited chapters do not establish OEE fixed-width shifts or exact behavior. |
| 4.2 | R89: Project 2 | Retain as optional. Half-adder and full-adder sum/carry concepts. Read the linked project as optional background; do not publish its project solutions. |
| 4.3 | R89: Project 2 | Retain as optional. Adder-chain concept; adapt sixteen-bit addition to eight-bit modulo-256 behavior. Read the linked project as optional background; do not publish its project solutions. |
| 4.4 | R89: Project 2 | Retain as optional. ALU structure; use OEE's selector and permitted operations. Read the linked project as optional background; do not publish its project solutions. |
| 4.5 | R89: Project 2 | Retain as optional. Status output concept; OEE requires the selected result's zero signal. Read the linked project as optional background; do not publish its project solutions. |
| 4.6 | R93: Topics “Signal inspection” | Retain as optional. Inspect carry or selector signals; use independent expectations. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed. |
| 5.1 | R89: Project 5 | Retain as optional. Compare processor component roles; Hack's datapath is different. Read the linked project as optional background; do not publish its project solutions. |
| 5.2 | R89: Project 5 | Retain as optional. Control and state updates as background only; do not assume Hack timing matches OEE. Read the linked project as optional background; do not publish its project solutions. |
| 5.3 | R89: Project 5 | Retain as optional. Concept of fetching instructions; OEE defines two-byte encoding. Read the linked project as optional background; do not publish its project solutions. |
| 5.4 | R89: Project 5 | Retain as optional. Concept of instruction execution; no claim of OEE atomic transition equivalence. Read the linked project as optional background; do not publish its project solutions. |
| 6.1 | R89: Project 4 | Retain as optional. Instruction encoding concept; not OEE assembler syntax. Read the linked project as optional background; do not publish its project solutions. |
| 6.2 | R89: Project 4 | Retain as optional. Data movement concept; use OEE's permitted locations. Read the linked project as optional background; do not publish its project solutions. |
| 6.3 | R89: Project 4 | Retain as optional. Arithmetic instruction concept; OEE defines ADDI, ANDI and Z. Read the linked project as optional background; do not publish its project solutions. |
| 6.4 | R89: Project 4 | Retain as optional. Branching concept; OEE defines taken versus untaken validation. Read the linked project as optional background; do not publish its project solutions. |
| 6.5 | R89: Project 4 | Retain as optional. Instruction tracing practice; use the exact OEE encoding and machine state. Read the linked project as optional background; do not publish its project solutions. |
| 7.1 | R89: Project 5 | Retain as optional. Memory-mapped device concept; not OEE's 0xF0/0xF1 latches. Read the linked project as optional background; do not publish its project solutions. |
| 7.2 | R89: Project 5 | Retain as optional. Keyboard and display examples; follow the OEE direction and initialization rules. Read the linked project as optional background; do not publish its project solutions. |
| 7.3 | R96: Sections “20.5 The three modes of transfer”, “20.6 Programmed I/O”, “20.7 Interrupt-initiated I/O” | Retain as optional. Conceptual comparison of polling and interrupts; OEE implements no interrupts. |
| 7.4 | B4: Chapters 36, 39, 40 | Retain as optional. Persistent storage and file-system context; deeper than the required teaching model. |
| 7.5 | R94: Topics “PreBoot”, “Windows Boot Manager”, “Windows OS Loader”, “Windows NT OS Kernel” | Retain as optional. Windows-specific example; distinguish real boot stages from OEE image initialization. |
| 7.6 | B4: Chapter 2 | Retain as optional. Operating-system context; not an OS running on the reference machine. |
| 8.1 | R89: Project 5 | Retain as optional. Conceptual component integration; compare with OEE's distinct architecture. Read the linked project as optional background; do not publish its project solutions. |
| 8.2 | R89: Projects 4, 5 | Retain as optional. Program-to-output concept; OEE defines the actual state sequence. Read the linked project as optional background; do not publish its project solutions. |
| 8.3 | R93: Topics “Signal inspection” | Retain as optional. Optional inspection of circuit faults; not an instruction-set fault oracle. Requires an accessible desktop environment; standalone JAR needs Java 21 or newer. Other suitable simulators are allowed. |
| 8.4 | B4: Chapters 2, 36 | Retain as optional. Contrast real OS and I/O responsibilities with the simplified teaching model. |

## Uncovered requirements

- Module 1: No independently verified complete account of the teaching model, integrated-circuit history or address-versus-value distinction. Actual OEE eight-bit interpretations and AS1 evidence must come from the canonical course.
- Module 2: External gate demonstrations and supplied tests do not establish independently derived complete truth tables, learner wiring or AS1 evidence. OEE determines the required circuit artifacts.
- Module 3: No complete external reference for OEE's four eight-bit cells, defined clock edge/reset, exclusive bus ownership or independent AS2 traces. Hack registers are sixteen-bit; its RAM8 has eight registers. Use OEE for exact behavior.
- Module 4: The Hack ALU selectors, width and status behavior differ. External resources do not establish modulo-256 traces, selected-result zero logic or independently justified AS2 checks.
- Module 5: No external project implements OEE's two-byte fetch/decode, even PC, complete next-state commit or atomic fault semantics. Clock/control and execution investigations require the original course model.
- Module 6: All opcode, operand, alignment, RAM/device address, taken/untaken JZ and fault behavior is source-only. No checked external resource implements invalid-instruction lesson 6.6; canonical OEE bytes and state traces are required.
- Module 7: No external resource establishes OEE's exact display/keyboard latch semantics or program-image initialization. The teaching machine has no interrupts or OS. Boot and storage examples are real-system background, not required extensions.
- Module 8: No identified external project supplies OEE's exact end-to-end program bytes, PC/A/Z, fault and device trace or AS3 defense. Model boundaries and all required integration evidence must be drawn from the canonical course.

Lessons 1.6 and 6.6 remain source-only. No paid material, extra lessons, labs or assessments are introduced. A reviewer must explicitly approve the proposed dispositions and limitations before the activation PR is merged. The source checks verify identity and mechanics, not that editorial judgment.
