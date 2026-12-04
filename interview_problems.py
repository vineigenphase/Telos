"""
Interview problem bank.

Every problem is written for this app. A few deliberately put a fresh twist on a
classic idea (interviewers recycle ideas too), but none is copied from a past paper.

Fields
  id, subject, title, topic, difficulty (1 easy warm-up, 2 standard, 3 stretch)
  prompt      what the candidate sees on the board (LaTeX in $...$)
  hints       escalating hints; the tutor reveals them one at a time, only when stuck
  insights    what the tutor is listening for
  solution    full solution sketch (tutor-only, never shown during the interview)
  followups   extensions once the main problem is cracked
"""

SUBJECTS = {
    "maths": {
        "name": "Mathematics",
        "blurb": "Proof, curve sketching, counting and functional equations.",
        "teaser": r"Find every $f$ with $f(x) + 2f(1-x) = x^2$.",
    },
    "physics": {
        "name": "Physics",
        "blurb": "Estimation, mechanics, fields and what the equations really mean.",
        "teaser": "You throw a wrench forwards from the ISS. Where is it one orbit later?",
    },
    "engineering": {
        "name": "Engineering",
        "blurb": "Structures, fluids, heat and design trade-offs from first principles.",
        "teaser": "Why can't you build a 1 km tall Eiffel Tower out of the same steel?",
    },
    "natsci": {
        "name": "Natural Sciences",
        "blurb": "Biology, chemistry and earth science, with real numbers attached.",
        "teaser": "When you lose a kilogram of fat, where does it physically go?",
    },
}

# Engineering branches, offered when a student starts an Engineering interview.
# "general" is every engineering problem; the others draw on the problems
# tagged for them in PROBLEM_TRACKS (a problem can suit more than one branch).
ENGINEERING_TRACKS = {
    "mech": {"name": "Mechanical", "blurb": "Structures, materials, machines and heat."},
    "aero": {"name": "Aeronautical", "blurb": "Flight, lift, drag and propulsion."},
    "chem": {"name": "Chemical", "blurb": "Fluids, heat transfer, energy and process control."},
    "general": {"name": "General engineering", "blurb": "Any of them: every engineering problem."},
}

# Every engineering problem must appear here; test_interview checks it, so a
# new problem cannot silently drop out of every branch but General.
PROBLEM_TRACKS = {
    "e-triangles": ("mech",),
    "e-giant-tower": ("mech",),
    "e-power-line-sag": ("mech",),
    "e-rocket-stages": ("aero",),
    "e-tank-drain": ("mech", "chem"),
    "e-shower-oscillation": ("mech", "chem"),
    "e-rail-expansion": ("mech",),
    "e-diving-board": ("mech",),
    "e-coffee-milk": ("mech", "chem"),
    "e-water-tower": ("chem",),
    "e-cycling-power": ("mech", "aero"),
    "e-dam-wedge": ("mech",),
    "e-chain-and-arch": ("mech",),
    "e-heat-pump-limit": ("mech", "chem"),
    "e-wind-turbine": ("mech", "aero"),
    "e-flagpole-buckling": ("mech",),
    "e-hot-brakes": ("mech",),
    "e-jet-wing-area": ("aero",),
    "e-wobbly-footbridge": ("mech",),
    "e-ev-battery-mass": ("mech", "chem"),
    # interview_problems_aero.py
    "e-aero-headwind": ("aero",),
    "e-aero-inverted": ("aero",),
    "e-aero-glide-ratio": ("aero",),
    "e-aero-pitot": ("aero",),
    "e-aero-banked-turn": ("aero", "mech"),
    "e-aero-launch-east": ("aero",),
    "e-aero-mach-cone": ("aero",),
    "e-aero-min-drag": ("aero",),
    "e-aero-hover-power": ("aero", "mech"),
    "e-aero-span": ("aero",),
}

PROBLEMS = [
    # ------------------------------------------------------------------ MATHS
    {
        "id": "m-reciprocal-fold",
        "subject": "maths",
        "title": "Folding a function",
        "topic": "Functions and induction",
        "difficulty": 1,
        "prompt": r"Let $f(x) = \dfrac{x}{1+x}$ for $x > 0$. Write $f^{n}$ for $f$ applied $n$ times. Find a formula for $f^{n}(x)$ and prove it.",
        "hints": [
            "Try computing $f(f(x))$ and $f(f(f(x)))$ by hand. What do you notice?",
            r"Look at $\dfrac{1}{f(x)}$. How does it relate to $\dfrac{1}{x}$?",
            r"$\dfrac{1}{f(x)} = \dfrac{1}{x} + 1$. So each application adds 1 to the reciprocal.",
        ],
        "insights": [
            "Spots the pattern from small cases",
            "Switches to reciprocals, which turns the iteration into adding 1",
            "Proves the formula by induction rather than just asserting it",
        ],
        "solution": r"$1/f(x) = (1+x)/x = 1/x + 1$, so $1/f^{n}(x) = 1/x + n$ and $f^{n}(x) = x/(1+nx)$. Induction: true for $n=1$; if $f^{k}(x) = x/(1+kx)$ then $f^{k+1}(x) = f(x/(1+kx))$, whose reciprocal is $(1+kx)/x + 1 = (1+(k+1)x)/x$. As $n \to \infty$, $f^{n}(x) \to 0$ like $1/n$.",
        "followups": [
            r"What happens to $f^{n}(x)$ as $n \to \infty$, and how fast?",
            r"Can you find a function $g$ with $g(g(x)) = f(x)$? (Answer: $g(x) = x/(1+x/2)$.)",
        ],
    },
    {
        "id": "m-square-plus-eleven",
        "subject": "maths",
        "title": "When is it a square?",
        "topic": "Number theory",
        "difficulty": 1,
        "prompt": r"Find all positive integers $n$ for which $n^2 + 2n + 12$ is a perfect square.",
        "hints": [
            "Can you rewrite $n^2 + 2n + 12$ to look more like a square?",
            r"Complete the square: $(n+1)^2 + 11 = m^2$. Now rearrange.",
            r"$m^2 - (n+1)^2 = 11$ factorises. 11 is prime.",
        ],
        "insights": [
            "Completes the square",
            "Uses difference of two squares",
            "Uses that 11 is prime to pin down the factor pair, and checks the answer",
        ],
        "solution": r"$(m-n-1)(m+n+1) = 11$. Both factors are positive integers with the second larger, so $m-n-1 = 1$, $m+n+1 = 11$, giving $m = 6$, $n = 4$. Check: $16 + 8 + 12 = 36$. Only $n = 4$.",
        "followups": [
            r"Replace 12 with $k$. For which $k$ are there infinitely many solutions? (Only $k = 1$.)",
            r"With $k$ in place of 12, how does the number of solutions relate to the factors of $k - 1$?",
        ],
    },
    {
        "id": "m-ramps",
        "subject": "maths",
        "title": "A staircase of ramps",
        "topic": "Curve sketching and integration",
        "difficulty": 2,
        "prompt": r"Let $y = \lfloor x \rfloor \,(x - \lfloor x \rfloor)$ for $x \ge 0$. Sketch the graph, then find $\displaystyle\int_0^N y\,dx$ for a positive integer $N$.",
        "hints": [
            r"What does the graph look like on $[0,1)$? On $[1,2)$? On $[n, n+1)$?",
            r"On $[n, n+1)$ the graph is the straight line $y = n(x - n)$, a ramp from 0 up to (almost) $n$.",
            r"Each ramp is a triangle with base 1 and height $n$. Add up the areas.",
        ],
        "insights": [
            "Treats the function piece by piece on each unit interval",
            "Notices the jumps back to 0 at each integer",
            "Turns the integral into a simple sum of triangle areas",
        ],
        "solution": r"On $[n,n+1)$, $y = n(x-n)$, so area $= n/2$. Total $= \sum_{n=0}^{N-1} n/2 = N(N-1)/4$.",
        "followups": [
            r"Where does the line $y = x/2$ meet this graph? (At $x = 0$ and $x = 2n^2/(2n-1)$ for each $n \ge 2$; no intersection on $[1,2)$.)",
            r"Roughly how does $\int_0^N y\,dx$ compare with $\int_0^N x/2\,dx$ for large $N$? Explain the factor of one half.",
        ],
    },
    {
        "id": "m-dice-duel",
        "subject": "maths",
        "title": "An unfair duel",
        "topic": "Probability",
        "difficulty": 2,
        "prompt": "Alice and Bob take turns rolling a fair die, Alice first. Alice wins as soon as she rolls a 6. Bob wins as soon as he rolls a 5 or 6. What is the probability that Alice wins?",
        "hints": [
            "What has to happen in the first round for the game to carry on?",
            r"If both fail in round one, the game is in exactly the same state as at the start. Call Alice's winning probability $p$ and write an equation.",
            r"$p = \tfrac16 + \tfrac56 \cdot \tfrac23 \cdot p$.",
        ],
        "insights": [
            "Uses the self-similarity of the game instead of summing a series (or sums the geometric series correctly)",
            "Sanity-checks the answer: Alice moves first but has the harder target",
        ],
        "solution": r"$p = 1/6 + (5/9)p$, so $(4/9)p = 1/6$ and $p = 3/8$. Bob wins with probability $5/8$.",
        "followups": [
            r"If Alice still needs a 6 and moves first, what success probability $q$ per turn should Bob have to make the game fair? ($q = 1/5$.) Can a single die roll give that?",
            "How could you use the die to simulate an event of probability exactly 1/5?",
        ],
    },
    {
        "id": "m-odd-odd-squares",
        "subject": "maths",
        "title": "Two odd digits",
        "topic": "Number theory and proof",
        "difficulty": 2,
        "prompt": "Prove that no perfect square ends in two odd digits (for example, no square ends in 13, 35 or 79).",
        "hints": [
            "If a square ends in an odd digit, what can you say about the number being squared?",
            r"Odd squares are always $1 \bmod 4$ (in fact $1 \bmod 8$). What does that say about the last two digits?",
            r"Write the last two digits as $10t + u$ with $t, u$ odd. Work out $10t + u \bmod 4$, then check which units digits squares can actually have.",
        ],
        "insights": [
            "Reduces to looking at the last two digits only (working mod 100, then mod 4)",
            "Uses that odd squares are 1 mod 4",
            "Combines with the list of possible last digits of squares",
        ],
        "solution": r"If $n^2$ ends in an odd digit, $n$ is odd, so $n^2 \equiv 1 \pmod 4$. The last two digits $10t+u$ satisfy $10t + u \equiv n^2 \pmod 4$. With $t$ odd, $10t \equiv 2 \pmod 4$, so $u \equiv 3 \pmod 4$, meaning $u = 3$ or $7$. But squares only end in 0, 1, 4, 5, 6, 9. Contradiction.",
        "followups": [
            "Can a square end in two equal non-zero digits? (Yes: 1444 = 38², ending 44. Ask which pairs are possible.)",
            "Can a square end in 2026?",
        ],
    },
    {
        "id": "m-swap-equation",
        "subject": "maths",
        "title": "A function that talks to its mirror",
        "topic": "Functional equations",
        "difficulty": 1,
        "prompt": r"Find all functions $f:\mathbb{R}\to\mathbb{R}$ such that $f(x) + 2f(1-x) = x^2$ for every real $x$.",
        "hints": [
            r"What happens if you replace $x$ with $1 - x$ everywhere?",
            r"You now have two equations in the two unknowns $f(x)$ and $f(1-x)$.",
            r"Solve the simultaneous equations $a + 2b = x^2$ and $2a + b = (1-x)^2$.",
        ],
        "insights": [
            "Substitutes $x \\to 1-x$ to get a second equation",
            "Solves the linear system and checks the answer in the original equation",
            "Says why this is the only solution",
        ],
        "solution": r"Substituting gives $f(1-x) + 2f(x) = (1-x)^2$. Solving: $3f(x) = 2(1-x)^2 - x^2$, so $f(x) = (x^2 - 4x + 2)/3$. Check: $f(1-x) = (x^2 + 2x - 1)/3$, and $f(x) + 2f(1-x) = x^2$. Uniqueness follows because the linear system has a unique solution for each $x$.",
        "followups": [
            r"What about $f(x) + f(1-x) = x^2$? (No solutions: substituting gives $x^2 = (1-x)^2$ for all $x$, which is false.)",
            r"For which constants $c$ does $f(x) + c\,f(1-x) = x^2$ have a unique solution?",
        ],
    },
    {
        "id": "m-one-or-three",
        "subject": "maths",
        "title": "Ones and threes",
        "topic": "Recurrences and counting",
        "difficulty": 2,
        "prompt": r"You climb a staircase of $n$ steps, taking either 1 or 3 steps at a time. Let $a_n$ be the number of ways to reach the top. Find a recurrence for $a_n$, compute $a_{10}$, and estimate how fast $a_n$ grows.",
        "hints": [
            "Think about the very last move you make.",
            r"The last move is a 1-step or a 3-step, so $a_n = a_{n-1} + a_{n-3}$. What are the starting values?",
            r"For growth, try $a_n \approx C\lambda^n$ and substitute into the recurrence.",
        ],
        "insights": [
            "Conditions on the last step to get the recurrence",
            "Gets the initial conditions right ($a_0 = a_1 = a_2 = 1$)",
            r"Finds the growth rate from $\lambda^3 = \lambda^2 + 1$",
        ],
        "solution": r"$a_n = a_{n-1} + a_{n-3}$ with $a_0 = a_1 = a_2 = 1$. Sequence: 1, 1, 1, 2, 3, 4, 6, 9, 13, 19, 28, so $a_{10} = 28$. Growth: $\lambda^3 = \lambda^2 + 1$, $\lambda \approx 1.466$.",
        "followups": [
            r"For which $n$ is $a_n$ even? (The parities repeat with period 7: $a_n$ is even exactly when $n \equiv 3, 5, 6 \pmod 7$.)",
            "Why must the parity sequence eventually repeat, before you even compute it?",
        ],
    },
    {
        "id": "m-symmetric-integral",
        "subject": "maths",
        "title": "An integral that eats itself",
        "topic": "Integration and symmetry",
        "difficulty": 2,
        "prompt": r"Evaluate $\displaystyle I = \int_{-1}^{1} \frac{x^2}{1 + e^{x}}\,dx$.",
        "hints": [
            "Direct integration looks hopeless. Is there any symmetry in the limits?",
            r"Substitute $x = -u$. What does the integrand become?",
            r"You should get $I = \int_{-1}^{1} \frac{x^2 e^x}{1+e^x}\,dx$. Now add the two expressions for $I$.",
        ],
        "insights": [
            "Recognises that a symmetric interval invites $x \\to -x$",
            "Adds the two forms so the awkward denominator cancels",
        ],
        "solution": r"With $x \to -x$: $I = \int_{-1}^{1} \frac{x^2}{1+e^{-x}}dx = \int_{-1}^{1}\frac{x^2 e^x}{1+e^x}dx$. Adding: $2I = \int_{-1}^1 x^2\,dx = 2/3$, so $I = 1/3$.",
        "followups": [
            r"Generalise: for which functions $g$ does $\int_{-a}^{a} \frac{g(x)}{1+e^{x}}dx = \int_0^a g(x)\,dx$? (Any even $g$.)",
            "Why does the trick fail for odd functions, and what happens instead?",
        ],
    },
    {
        "id": "m-corner-circles",
        "subject": "maths",
        "title": "Circles in the corner",
        "topic": "Coordinate geometry",
        "difficulty": 1,
        "prompt": r"A circle touches both positive coordinate axes and passes through the point $(2, 1)$. Find its radius.",
        "hints": [
            "If a circle touches both axes in the first quadrant, where must its centre be?",
            r"The centre is $(r, r)$. Write down the condition that $(2,1)$ lies on the circle.",
            r"You get a quadratic in $r$. Don't throw away either root without thinking.",
        ],
        "insights": [
            "Places the centre at $(r, r)$",
            "Finds both radii and explains geometrically why there are two",
            "Notices the product of the radii equals $a^2 + b^2$",
        ],
        "solution": r"$(2-r)^2 + (1-r)^2 = r^2 \Rightarrow r^2 - 6r + 5 = 0$, so $r = 1$ or $r = 5$. Both work: a small circle and a large circle through the same point.",
        "followups": [
            r"For which points $(a, b)$ in the first quadrant is there exactly one such circle? (Discriminant $8ab = 0$, so only points on the axes.)",
            r"Show the two radii always multiply to $a^2 + b^2$. Is there a geometric reason?",
        ],
    },
    {
        "id": "m-squaring-map",
        "subject": "maths",
        "title": "Square and subtract two",
        "topic": "Sequences and clever substitution",
        "difficulty": 3,
        "prompt": r"Define $x_{n+1} = x_n^2 - 2$ with $x_0 = \tfrac52$. Find a closed form for $x_n$.",
        "hints": [
            "Compute $x_1$ and $x_2$. Do the numbers look familiar in any way?",
            r"Try writing $x_0 = t + \tfrac1t$. What is $x_0^2 - 2$ in terms of $t$?",
            r"$(t + 1/t)^2 - 2 = t^2 + 1/t^2$. So squaring $t$ is all that happens each step.",
        ],
        "insights": [
            r"Finds the substitution $x = t + 1/t$",
            "Sees that the map just squares $t$",
            r"Connects to the cosine double-angle formula for $|x_0| \le 2$",
        ],
        "solution": r"$5/2 = 2 + 1/2$, so $t = 2$ and $x_n = 2^{2^n} + 2^{-2^n}$. Check: $x_1 = 17/4 = 4 + 1/4$.",
        "followups": [
            r"For which starting values $x_0$ does the sequence stay bounded? (Exactly $-2 \le x_0 \le 2$; write $x_0 = 2\cos\theta$ to get $x_n = 2\cos(2^n\theta)$.)",
            r"Can you find an $x_0$ where the sequence repeats with period 3?",
        ],
    },
    # ---------------------------------------------------------------- PHYSICS
    {
        "id": "p-spinning-weight",
        "subject": "physics",
        "title": "Lighter in London",
        "topic": "Circular motion and estimation",
        "difficulty": 1,
        "prompt": "Because the Earth rotates, a bathroom scale reads slightly less than your true weight. Estimate by roughly what fraction your reading in London differs from your reading at the North Pole (ignore the Earth's shape).",
        "hints": [
            "At the pole you are not moving in a circle. In London you are. What provides the centripetal force?",
            r"Your circle has radius $R\cos\phi$, where $\phi \approx 51.5^\circ$ is London's latitude. What is the angular speed of the Earth?",
            r"$\omega \approx 2\pi / 86400 \approx 7.3\times10^{-5}\ \text{s}^{-1}$. Find $\omega^2 R\cos\phi$, then take the part pointing straight up.",
        ],
        "insights": [
            "Identifies the radius of rotation as $R\\cos\\phi$, not $R$",
            "Gets the order of magnitude right (about 0.1 to 0.3 percent)",
            "Mentions that the vertical component brings another factor of $\\cos\\phi$",
        ],
        "solution": r"$\omega^2 R \approx (7.3\times10^{-5})^2 \times 6.4\times10^{6} \approx 0.034\ \text{m s}^{-2}$. At $51.5^\circ$, the vertical component is $\omega^2 R\cos^2\phi \approx 0.034 \times 0.39 \approx 0.013\ \text{m s}^{-2}$, about $0.13\%$ of $g$. (The measured difference is closer to 0.2%, because the Earth bulges at the equator.)",
        "followups": [
            "How fast would the Earth have to spin for you to feel weightless at the equator? How long would a day be?",
            "Why does the Earth's oblateness make the real difference larger?",
        ],
    },
    {
        "id": "p-jar-cart",
        "subject": "physics",
        "title": "Two balls in a jar",
        "topic": "Pressure, buoyancy and acceleration",
        "difficulty": 2,
        "prompt": "A sealed jar is completely full of water. A ping-pong ball is tied by a string to the bottom, and a steel ball hangs on a string from the lid. The jar sits on a cart, which suddenly accelerates to the right. Which way does each string tilt, and why?",
        "hints": [
            "Start with the steel ball. Forget the water for a moment: what would a pendulum do in an accelerating cart?",
            "When the cart accelerates, the water is pushed toward the back of the jar, so there is a pressure gradient inside. Which way does it push?",
            r"Think of an 'effective gravity' $\vec g_{\text{eff}} = \vec g - \vec a$. Dense things 'fall' along it; buoyant things 'rise' against it.",
        ],
        "insights": [
            "Steel ball tilts backwards (left), like a normal pendulum",
            "Ping-pong ball tilts forwards (right), in the direction of acceleration",
            "Explains via the horizontal pressure gradient or effective gravity, not just intuition",
        ],
        "solution": r"In the cart frame there is an effective gravity $\vec g - \vec a$, pointing down and to the left. The steel ball is denser than water, so it hangs along that direction and tilts left. The ping-pong ball is less dense, so buoyancy pushes it against the effective gravity: up and to the right. Equivalently, pressure is higher at the back of the jar, pushing the light ball forward.",
        "followups": [
            "What if the cart moves at constant speed in a circle instead?",
            "What happens to a helium balloon inside a car that brakes hard?",
        ],
    },
    {
        "id": "p-room-molecules",
        "subject": "physics",
        "title": "Crowded air",
        "topic": "Kinetic theory and estimation",
        "difficulty": 2,
        "prompt": "Estimate how many air molecules are in this room, and roughly how far one of them travels before hitting another.",
        "hints": [
            "What size is a typical room? What's the pressure and temperature?",
            r"Use $pV = NkT$ to find $N$, or the number density $n = p/kT$.",
            r"For the travel distance, picture a molecule sweeping out a cylinder of cross-section $\sigma = \pi d^2$, with $d$ a molecular diameter (about $3\times10^{-10}$ m). How long can that cylinder be before it contains one other molecule?",
        ],
        "insights": [
            "Chooses sensible numbers and states them",
            "Gets $n \\approx 2.5\\times10^{25}$ per cubic metre",
            "Builds the mean free path $\\lambda \\sim 1/(n\\sigma)$ from a physical picture",
        ],
        "solution": r"Room $\approx 5\times4\times3 = 60\ \text{m}^3$. $n = p/kT \approx 10^5/(1.4\times10^{-23}\times300) \approx 2.4\times10^{25}\ \text{m}^{-3}$, so $N \approx 1.5\times10^{27}$. Mean free path $\lambda \approx 1/(\sqrt2\,n\pi d^2) \approx 1/(1.4\times2.4\times10^{25}\times4\times10^{-19}) \approx 7\times10^{-8}$ m, about 70 nm, roughly 200 molecular diameters.",
        "followups": [
            "Molecules move at about 500 m/s, yet a smell takes minutes to cross a room. Reconcile these.",
            "How does the mean free path change at the top of Everest?",
        ],
    },
    {
        "id": "p-sliding-rope",
        "subject": "physics",
        "title": "Rope off a table",
        "topic": "Energy and variable-mass motion",
        "difficulty": 2,
        "prompt": r"A uniform rope of length $L$ lies on a smooth table with a length $x_0$ hanging over the edge. It is released from rest. How fast is it moving at the moment it completely leaves the table?",
        "hints": [
            "Is there any friction? What does that suggest you use?",
            "Track the gravitational potential energy of the hanging part. Where is its centre of mass?",
            r"Hanging part of length $x$ has mass $mx/L$ and centre of mass at depth $x/2$, so its potential energy is $-\frac{m g x^2}{2L}$.",
        ],
        "insights": [
            "Uses energy conservation instead of forces",
            "Gets the potential energy of the hanging section right",
            "Can also write the equation of motion $\\ddot x = gx/L$",
        ],
        "solution": r"Energy: $\tfrac12 m v^2 = \frac{mg}{2L}(L^2 - x_0^2)$, so $v = \sqrt{g(L^2 - x_0^2)/L}$. The equation of motion is $\ddot x = (g/L)x$, giving $x = x_0\cosh(\sqrt{g/L}\,t)$.",
        "followups": [
            "How long does the rope take to leave the table? What happens as $x_0 \\to 0$, and why does that make sense?",
            "What changes if the rope is piled in a heap at the edge rather than laid out flat?",
        ],
    },
    {
        "id": "p-slit-pipe",
        "subject": "physics",
        "title": "A magnet in a slit pipe",
        "topic": "Electromagnetic induction",
        "difficulty": 2,
        "prompt": "A strong magnet dropped down a vertical copper pipe falls very slowly. Explain why. Then predict what happens if the pipe has a thin slit cut along its whole length.",
        "hints": [
            "As the magnet falls, what happens to the magnetic flux through a ring of the pipe just below it?",
            "Changing flux induces currents in the copper. Which way do they flow, and what do they do to the magnet (think Lenz)?",
            "Those induced currents flow around the circumference of the pipe. What does a slit do to a current that wants to go round in a loop?",
        ],
        "insights": [
            "Explains eddy currents and Lenz's law as the cause of the drag",
            "Notes that the magnet reaches a terminal speed where magnetic drag balances weight",
            "Realises the slit breaks the circumferential current path, so the magnet falls much faster",
        ],
        "solution": "Below the magnet, flux increases; above it, flux decreases. Copper rings carry induced currents that repel the approaching magnet and attract the departing one, so both effects slow it. Drag grows with speed, so it reaches a terminal velocity. A slit along the pipe cuts every loop, so the large circulating currents cannot flow; only small local eddies remain and the magnet falls much faster.",
        "followups": [
            "How would the terminal speed change if you used an aluminium pipe of the same size? A pipe with a thicker wall?",
            "Where does the gravitational potential energy go?",
        ],
    },
    {
        "id": "p-droplet-wobble",
        "subject": "physics",
        "title": "Wobbling water drops",
        "topic": "Dimensional analysis",
        "difficulty": 2,
        "prompt": "A small floating drop of water in the space station wobbles when nudged. How does its wobble frequency depend on its radius? Use only dimensional reasoning.",
        "hints": [
            "What physical quantities could possibly matter? Think about what pulls the drop back into a sphere.",
            r"Try surface tension $\gamma$ (units N/m), density $\rho$ and radius $R$.",
            r"Write $f \propto \gamma^a \rho^b R^c$ and match the powers of kg, m and s.",
        ],
        "insights": [
            "Identifies surface tension as the restoring effect and density as the inertia",
            "Does the dimensional analysis cleanly",
            "Interprets the result: smaller drops wobble faster",
        ],
        "solution": r"$\gamma$ has units kg s$^{-2}$. Matching: $f \propto \sqrt{\gamma/(\rho R^3)}$. A drop of radius 1 cm gives $f \sim \sqrt{0.07/(1000\times10^{-6})} \approx 8$ Hz (up to a constant of order 1).",
        "followups": [
            "On Earth, a big puddle sloshes because of gravity instead. Redo the analysis with $g$ instead of $\\gamma$.",
            "At what size do gravity and surface tension matter equally? (The capillary length, about 2.7 mm for water.)",
        ],
    },
    {
        "id": "p-zeno-ball",
        "subject": "physics",
        "title": "Infinitely many bounces",
        "topic": "Mechanics and series",
        "difficulty": 1,
        "prompt": r"A ball is dropped from height $h$. Each bounce returns it with a fraction $e$ of its impact speed ($0 < e < 1$). Does it bounce forever? Find the total distance travelled and the total time before it comes to rest.",
        "hints": [
            "If it lands with speed $v$ and leaves with speed $ev$, how high does it go next time?",
            "Heights form a geometric sequence. What about the times between bounces?",
            r"First fall takes $t_0 = \sqrt{2h/g}$. The flight after the $k$-th bounce lasts $2e^k t_0$.",
        ],
        "insights": [
            "Sees that heights scale by $e^2$ and flight times by $e$",
            "Sums both geometric series correctly",
            "Resolves the 'infinitely many bounces in finite time' paradox",
        ],
        "solution": r"Distance: $h + 2h(e^2 + e^4 + \dots) = h\frac{1+e^2}{1-e^2}$. Time: $t_0 + 2t_0(e + e^2 + \dots) = \sqrt{2h/g}\,\frac{1+e}{1-e}$. Infinitely many bounces, but finite total time.",
        "followups": [
            "Real balls do stop. Which assumption breaks down at very small bounce heights?",
            "Measure $e$ for a ball using only a phone's microphone. How?",
        ],
    },
    {
        "id": "p-iss-wrench",
        "subject": "physics",
        "title": "Throwing a wrench in orbit",
        "topic": "Orbital mechanics",
        "difficulty": 3,
        "prompt": "An astronaut on the ISS throws a wrench straight forwards, along the direction of the station's orbit, at a few metres per second. Where is the wrench relative to the station one full orbit later?",
        "hints": [
            "Intuition says 'ahead'. But what does a small speed boost do to the shape and size of an orbit?",
            "A forward kick makes the orbit slightly elliptical, with the throw point as the lowest point. What happens to the semi-major axis?",
            "Bigger orbit means longer period (Kepler's third law). So who gets back to the throw point first?",
        ],
        "insights": [
            "Recognises that a prograde boost raises the orbit",
            "Uses Kepler's third law: longer period for the wrench",
            "Concludes the wrench ends up behind the station after one orbit, which is counter-intuitive",
        ],
        "solution": "Throwing forward adds energy, so the wrench moves on a slightly larger ellipse whose lowest point is the throw point. Its period is longer, so after one orbit it returns to the throw point later than the station. Relative to the ISS, it first drifts up and away, then falls behind; after one orbit it is behind the station by a distance that grows each orbit.",
        "followups": [
            "Estimate how far behind it is after one orbit if thrown at 1 m/s. (About $3\\,\\Delta v\\,T$: roughly 17 km for a 92-minute orbit.)",
            "So how do you catch up with something ahead of you in the same orbit?",
        ],
    },
    {
        "id": "p-ladder-network",
        "subject": "physics",
        "title": "An endless ladder",
        "topic": "Circuits and self-similarity",
        "difficulty": 2,
        "prompt": r"An infinite ladder of resistors has a resistance $R$ on each rung of one rail and a resistance $2R$ across each rung. What is the resistance between the two input terminals?",
        "hints": [
            "You can't add up infinitely many resistors directly. Is there anything self-similar about the network?",
            r"If you chop off the first section, what's left looks exactly like the whole ladder. Call its resistance $X$.",
            r"Then $X = R + \dfrac{2R \cdot X}{2R + X}$.",
        ],
        "insights": [
            "Uses self-similarity to set up an equation",
            "Solves it and rejects the negative root with a reason",
            "Checks the answer is sensible (between $R$ and $3R$)",
        ],
        "solution": r"$X(2R + X) = R(2R + X) + 2RX \Rightarrow X^2 - RX - 2R^2 = 0 \Rightarrow X = 2R$ (the root $-R$ is unphysical).",
        "followups": [
            "Now make every resistor $R$. (You get $R(1+\\sqrt5)/2$, the golden ratio.)",
            "If you cut the ladder after 3 sections, how close are you to the infinite answer?",
        ],
    },
    {
        "id": "p-kettle",
        "subject": "physics",
        "title": "The quiet kettle",
        "topic": "Thermal physics",
        "difficulty": 1,
        "prompt": "Estimate how long a 3 kW kettle takes to boil one litre of tap water. Then explain why kettles often get noisier as they heat up but go quieter just before they boil.",
        "hints": [
            r"Use $Q = mc\Delta T$. What's the specific heat capacity of water, and the starting temperature?",
            "For the noise: where does the water first get hot enough to make vapour bubbles?",
            "Bubbles that form at the hot element rise into cooler water. What happens to them there?",
        ],
        "insights": [
            "Gets roughly 2 minutes",
            "Explains that bubbles collapse in cooler water above, making the noise",
            "Realises that once all the water is near 100 °C, bubbles survive to the surface and the collapse noise stops",
        ],
        "solution": r"$Q = 1 \times 4200 \times 80 \approx 3.4\times10^5$ J, so $t \approx 3.4\times10^5 / 3000 \approx 110$ s. The noise comes from vapour bubbles collapsing as they meet cooler water. Near boiling, the water is uniformly hot, bubbles stop collapsing and the sound changes to a lower rumble.",
        "followups": [
            "Why does a kettle at the top of a mountain boil faster but make worse tea?",
            "What fraction of the electrical energy goes into heating the kettle itself and the air?",
        ],
    },
    # ------------------------------------------------------------ ENGINEERING
    {
        "id": "e-triangles",
        "subject": "engineering",
        "title": "Why everything is triangles",
        "topic": "Structures",
        "difficulty": 1,
        "prompt": "Bike frames, cranes and roof trusses are built from triangles. Why? And how many bars do you need, at minimum, to make a rigid flat frame with $j$ joints?",
        "hints": [
            "Make a square from four rods with pin joints at the corners. What happens when you push one corner?",
            "Why can't a triangle with pinned corners change shape?",
            r"Each joint in a plane has 2 degrees of freedom. The whole rigid body keeps 3 (two translations and one rotation). How many constraints do the bars have to supply?",
        ],
        "insights": [
            "Explains that a triangle's shape is fixed by its side lengths",
            "Counts degrees of freedom: $2j - 3$ bars",
            "Notes that the count is necessary but not sufficient (bars can be badly placed)",
        ],
        "solution": r"A pin-jointed quadrilateral is a mechanism; a triangle is determined by its three side lengths, so it is rigid. For $j$ joints in 2D: $2j$ freedoms, minus 3 rigid-body motions, so at least $2j - 3$ bars. A triangle: $j = 3$, $2(3)-3 = 3$ bars.",
        "followups": [
            "What's the equivalent count in 3D? ($3j - 6$.)",
            "Find a frame with exactly $2j - 3$ bars that is still not rigid.",
        ],
    },
    {
        "id": "e-giant-tower",
        "subject": "engineering",
        "title": "A ten-times Eiffel Tower",
        "topic": "Scaling laws",
        "difficulty": 2,
        "prompt": "Suppose you build an exact 10× scale copy of the Eiffel Tower (3 km tall) from the same steel. Would it stand up? What would you have to change?",
        "hints": [
            "If every length goes up by 10, what happens to the weight?",
            "What happens to the cross-sectional area of each leg that has to carry that weight?",
            "Stress is force divided by area. How does it scale with the size factor?",
        ],
        "insights": [
            "Weight scales as $L^3$, area as $L^2$, so stress scales as $L$",
            "Compares with the strength of steel and says the stress margin is the issue",
            "Mentions buckling and wind, and that real tall structures change shape (tapering, wider bases)",
        ],
        "solution": "Weight ×1000, cross-section ×100, so stress ×10. The real tower runs well below steel's yield stress, so a 10× version might just survive in compression but would be far closer to failure, and buckling (which depends on slenderness) and wind loads get much worse. You'd widen the base and thicken members more than proportionally. This is the same reason elephants have relatively thicker legs than gazelles.",
        "followups": [
            "Is there a maximum height for a tower of uniform steel? Estimate it.",
            "Why do insects survive falls that would kill a horse?",
        ],
    },
    {
        "id": "e-power-line-sag",
        "subject": "engineering",
        "title": "Pulling a cable straight",
        "topic": "Statics",
        "difficulty": 2,
        "prompt": "Power lines between pylons always sag. Could you pull one perfectly straight with enough tension? Estimate the tension needed for a cable weighing 20 N per metre, spanning 300 m, with a sag of 6 m.",
        "hints": [
            "Draw half the cable. What forces act on it?",
            "At the lowest point the tension is horizontal, $T$. Take moments about the support for the left half.",
            r"Half the weight, $wL/2$, acts at the middle of the half-span, $L/4$ from the support. That must balance $T \times$ sag.",
        ],
        "insights": [
            "Uses a free-body diagram of half the cable",
            "Derives $T \\approx wL^2/(8d)$",
            "Concludes zero sag needs infinite tension",
        ],
        "solution": r"Moments about a support for half the cable: $T d = (wL/2)(L/4)$, so $T = wL^2/(8d) = 20 \times 300^2 / 48 \approx 37{,}500$ N. As $d \to 0$, $T \to \infty$: a cable with weight can never be perfectly straight.",
        "followups": [
            "Engineers often want more sag in summer. Why does sag change with temperature?",
            "Is the true shape a parabola or something else? When is the parabola a good approximation?",
        ],
    },
    {
        "id": "e-rocket-stages",
        "subject": "engineering",
        "title": "Why rockets come in stages",
        "topic": "Propulsion",
        "difficulty": 2,
        "prompt": "A rocket's change in velocity is $\\Delta v = v_e \\ln(m_0/m_f)$. Use this to explain why orbital rockets are built in stages. Make it quantitative.",
        "hints": [
            "To reach low Earth orbit you need about 9.4 km/s of $\\Delta v$ including losses. A good engine has $v_e \\approx 3.5$ km/s. What mass ratio does one stage need?",
            r"$m_0/m_f = e^{9.4/3.5} \approx 15$. So 93% of the launch mass must be propellant. Can tanks, engines and payload fit in 7%?",
            "What happens to the rocket's performance if you throw away the empty tanks halfway?",
        ],
        "insights": [
            "Computes the single-stage mass ratio and sees it's brutal",
            "Explains that dropping dead mass improves the mass ratio of later stages",
            "Mentions the trade-off: more stages means more complexity and cost",
        ],
        "solution": r"Single stage: $m_0/m_f \approx 15$; structure plus engines are typically around 8–10% of a stage's mass, leaving almost nothing for payload. Two stages each need only $e^{4.7/3.5} \approx 3.8$, which is achievable with a useful payload because the first stage's empty tanks are discarded.",
        "followups": [
            "Why not 10 stages?",
            "How does reusability (landing the first stage) change the maths?",
        ],
    },
    {
        "id": "e-tank-drain",
        "subject": "engineering",
        "title": "Draining a tank, and a water clock",
        "topic": "Fluid mechanics",
        "difficulty": 2,
        "prompt": r"A cylindrical tank of cross-section $A$ drains through a small hole of area $a$ in the base. If the water starts at height $H$, how long does it take to empty? Then: what shape should a tank be so that the water level falls at a constant rate?",
        "hints": [
            r"How fast does water leave a small hole at depth $h$? (Think energy, or Torricelli.)",
            r"Volume flow out is $a\sqrt{2gh}$. That equals $-A\,\frac{dh}{dt}$.",
            r"For the second part, let the cross-section depend on height, $A(h)$, and demand that $dh/dt$ is constant.",
        ],
        "insights": [
            "Uses Torricelli's law",
            "Solves the separable equation",
            "For the water clock, finds $A \\propto \\sqrt h$, so radius $\\propto h^{1/4}$",
        ],
        "solution": r"$A\,\dot h = -a\sqrt{2gh}$, so $T = \frac{A}{a}\sqrt{2H/g}$. For constant $\dot h$: $A(h) \propto \sqrt h$, so for a round vessel $r \propto h^{1/4}$. Ancient water clocks used this flared shape.",
        "followups": [
            "In reality the jet narrows just after the hole (vena contracta). How would you account for it?",
            "Half the water drains in what fraction of the total time?",
        ],
    },
    {
        "id": "e-shower-oscillation",
        "subject": "engineering",
        "title": "The impossible hotel shower",
        "topic": "Control systems",
        "difficulty": 2,
        "prompt": "In an unfamiliar shower you turn the tap, it's too cold, you turn it more, it's suddenly scalding, you turn it back, it's freezing. Explain what's going on as an engineer, and suggest how to fix it, as a human and as a designer.",
        "hints": [
            "How long does it take for a change at the tap to reach you at the shower head?",
            "You adjust based on what you feel now, but what you feel reflects the tap position a few seconds ago. What does a delay do to a feedback loop?",
            "Think about the size of your corrections relative to that delay.",
        ],
        "insights": [
            "Identifies the transport delay in the pipe",
            "Explains that large corrections plus delay cause overshoot and oscillation",
            "Fixes: make small changes and wait; designers can shorten the pipe, use a thermostatic mixing valve, or mix near the outlet",
        ],
        "solution": "Water takes a few seconds to travel from the mixer to the head. Your feedback is delayed, so you over-correct (high gain plus delay gives oscillation). As a user: make smaller changes and wait one delay time. As a designer: reduce the delay (mix close to the outlet) or use a thermostatic valve that reacts to the mixed temperature locally.",
        "followups": [
            "Where else do delays cause oscillation? (Central heating, traffic, economic cycles.)",
            "Sketch temperature against time for a gentle and an aggressive user.",
        ],
    },
    {
        "id": "e-rail-expansion",
        "subject": "engineering",
        "title": "A bridge that grows",
        "topic": "Thermal expansion and stress",
        "difficulty": 1,
        "prompt": "A 1 km long steel bridge sees temperatures from −10 °C in winter to 30 °C in summer. By how much does its length change? If the ends were completely fixed, what stress would build up in the steel?",
        "hints": [
            r"Steel expands by about $12\times10^{-6}$ of its length per degree.",
            r"For the fixed case: stopping that expansion is like compressing the bar by the same strain. Use $\sigma = E\varepsilon$ with $E \approx 200$ GPa.",
            r"Strain $= \alpha\Delta T$.",
        ],
        "insights": [
            "Gets nearly half a metre of movement",
            "Finds roughly 100 MPa of thermal stress if constrained",
            "Links this to expansion joints and to buckled railway lines in heatwaves",
        ],
        "solution": r"$\Delta L = \alpha L \Delta T = 12\times10^{-6} \times 1000 \times 40 \approx 0.48$ m. If fixed: $\sigma = E\alpha\Delta T = 200\times10^9 \times 12\times10^{-6} \times 40 \approx 96$ MPa, a large fraction of mild steel's yield stress. Hence expansion joints.",
        "followups": [
            "Modern railways use continuous welded rail without gaps. How do they avoid buckling?",
            "Why is concrete reinforced with steel and not, say, aluminium?",
        ],
    },
    {
        "id": "e-diving-board",
        "subject": "engineering",
        "title": "Stiff or springy",
        "topic": "Beams and materials",
        "difficulty": 2,
        "prompt": r"The tip deflection of a cantilever is $\delta = \dfrac{F L^3}{3EI}$, with $I = \dfrac{w t^3}{12}$ for a rectangular cross-section of width $w$ and thickness $t$. A diving board is too bouncy. Compare doubling its width, doubling its thickness and halving its length. Then explain the shape of an I-beam.",
        "hints": [
            r"Plug each change into $\delta \propto L^3/(w t^3)$.",
            "Which change uses the least extra material for the most stiffness?",
            r"In bending, which parts of the cross-section are stretched or squashed the most? Where should material go to maximise $I$?",
        ],
        "insights": [
            "Width ×2 halves deflection; thickness ×2 divides it by 8; length ÷2 divides it by 8",
            "Notes doubling thickness and width use the same extra material, but thickness wins",
            "Explains I-beams put material far from the neutral axis",
        ],
        "solution": r"$\delta \propto L^3/(wt^3)$. Double $w$: $\delta/2$. Double $t$: $\delta/8$. Halve $L$: $\delta/8$. Material far from the neutral axis carries most of the bending stress, so I-beams concentrate it in flanges joined by a thin web, maximising $I$ per kilogram.",
        "followups": [
            "Why are bones hollow tubes rather than solid rods?",
            "Why don't we make beams infinitely thin and deep?",
        ],
    },
    {
        "id": "e-coffee-milk",
        "subject": "engineering",
        "title": "Milk now or milk later",
        "topic": "Heat transfer and modelling",
        "difficulty": 1,
        "prompt": "You want your coffee as hot as possible in ten minutes' time. Should you add cold milk straight away, or just before you drink it? Justify with a model.",
        "hints": [
            "How does the rate at which a cup loses heat depend on its temperature?",
            "Newton's law of cooling: rate of loss is proportional to the temperature difference with the room.",
            "If the coffee is hotter for the ten minutes, does it lose more or less heat?",
        ],
        "insights": [
            "Uses Newton's law of cooling and actually follows the model",
            "Concludes milk first (the cooler mixture loses heat more slowly), against most people's gut feeling",
            "Spots the subtle point: in the linear model the advantage comes from the milk being colder than the room; with room-temperature milk it makes no difference",
        ],
        "solution": r"Let the room be $T_r$, milk $T_m < T_r$ (from the fridge), coffee fraction $c$, cooling factor $e^{-kt}$. Milk first: $T_A = T_r + (cT_0 + (1-c)T_m - T_r)e^{-kt}$. Milk later: $T_B = c\,[T_r + (T_0 - T_r)e^{-kt}] + (1-c)T_m$. Then $T_A - T_B = (1-c)(T_r - T_m)(1 - e^{-kt}) > 0$. So add milk straight away. Physically: the cooler mixture loses heat more slowly. Interestingly, if the milk were at room temperature the two options would give the same result in this model.",
        "followups": [
            "Does evaporation change your answer? It depends strongly on surface temperature.",
            "How would you test this at home with a thermometer?",
        ],
    },
    {
        "id": "e-water-tower",
        "subject": "engineering",
        "title": "Why water towers are tall",
        "topic": "Fluid statics and flow",
        "difficulty": 1,
        "prompt": "A water tower's tank sits 30 m above a kitchen tap. What is the water pressure at the closed tap? Estimate the fastest the water could leave the open tap, and explain why the real flow is much slower.",
        "hints": [
            r"Hydrostatic pressure: $p = \rho g h$.",
            r"If no energy were lost, the potential energy of falling 30 m would all become kinetic energy. What speed is that?",
            "What happens to energy as water flows through hundreds of metres of narrow pipe?",
        ],
        "insights": [
            "Gets about 3 bar (3 atmospheres above atmospheric)",
            "Gets about 24 m/s from energy conservation",
            "Explains friction losses that grow with flow speed, and why tall buildings need pumps",
        ],
        "solution": r"$p = 1000 \times 9.8 \times 30 \approx 2.9\times10^5$ Pa, about 3 bar above atmospheric. Ideal speed $\sqrt{2gh} \approx 24$ m/s. Real taps give a few m/s because pipe friction losses grow roughly with the square of the speed and use up most of the head. Buildings taller than the tower need booster pumps.",
        "followups": [
            "Why are water towers so much wider than they are deep?",
            "What does the tower do for the water network at 7am when everyone showers at once?",
        ],
    },
    # ------------------------------------------------------------ NAT SCI
    {
        "id": "n-small-cells",
        "subject": "natsci",
        "title": "Why are cells so small?",
        "topic": "Biology and scaling",
        "difficulty": 1,
        "prompt": "Most cells are between 1 and 100 micrometres across. Why don't cells grow to the size of a football?",
        "hints": [
            "Where do nutrients and oxygen enter a cell, and where are they used?",
            "If you double a cell's radius, what happens to its surface area and its volume?",
            "Think about diffusion too: how does diffusion time scale with distance?",
        ],
        "insights": [
            "Surface area ∝ r², volume ∝ r³, so supply per unit of demand falls as 1/r",
            "Diffusion time ∝ distance², so big cells can't move things around internally",
            "Mentions exceptions (egg cells, nerve cells, giant algae) and how they cope",
        ],
        "solution": r"Exchange happens through the membrane (area $\propto r^2$) but demand is set by volume ($\propto r^3$). Also, diffusion time $\sim x^2/D$: with $D \sim 10^{-9}$ m²/s for small molecules in water, 10 μm takes about 0.1 s, but 10 cm would take months. Exceptions: eggs are mostly inert yolk; neurons are long but thin; some algae use cytoplasmic streaming.",
        "followups": [
            "How do large organisms solve the same problem? (Lungs, guts, circulation: increasing surface area and avoiding diffusion over long distances.)",
            "Why are bacteria generally smaller than eukaryotic cells?",
        ],
    },
    {
        "id": "n-heartbeats",
        "subject": "natsci",
        "title": "A mouse heart and an elephant heart",
        "topic": "Physiology and scaling",
        "difficulty": 2,
        "prompt": "A mouse's heart beats around 600 times a minute; an elephant's around 30. Propose an explanation, and predict how heart rate should scale with body mass.",
        "hints": [
            "Small animals have a lot of surface area for their volume. What does that mean for heat loss?",
            "To stay warm, smaller animals need a higher metabolic rate per kilogram. How does that relate to how much blood they need to pump?",
            r"Empirically, metabolic rate $\propto M^{3/4}$ (Kleiber's law). Heart size is roughly proportional to $M$. What does that give for heart rate?",
        ],
        "insights": [
            "Links metabolic rate per kilogram to surface-area-to-volume and heat loss",
            "Gets heart rate ∝ M^{-1/4} from metabolic rate ∝ M^{3/4} and stroke volume ∝ M",
            "Checks with the numbers: mass ratio about 2×10⁵, fourth root about 20, matching 600/30",
        ],
        "solution": r"Cardiac output $\propto$ metabolic rate $\propto M^{3/4}$. Stroke volume $\propto M$. So heart rate $\propto M^{-1/4}$. Mouse 25 g, elephant 5000 kg: ratio $2\times10^5$, and $(2\times10^5)^{1/4} \approx 21$. Observed: $600/30 = 20$.",
        "followups": [
            "Lifespan scales roughly as $M^{1/4}$. What does that imply about total heartbeats in a lifetime?",
            "Why might a simple surface-area argument predict $M^{2/3}$ instead of $M^{3/4}$?",
        ],
    },
    {
        "id": "n-road-salt",
        "subject": "natsci",
        "title": "Salting the roads",
        "topic": "Physical chemistry",
        "difficulty": 2,
        "prompt": "Why does salt stop roads icing? Estimate how much salt you need per kilogram of water to stop it freezing at −5 °C.",
        "hints": [
            "Think about the equilibrium between ice and water at 0 °C. What does dissolving something in the liquid do to that balance?",
            r"Freezing point depression: $\Delta T = i K_f m$, where $K_f = 1.86$ K kg/mol for water and $m$ is the molality.",
            r"NaCl splits into two ions, so $i \approx 2$.",
        ],
        "insights": [
            "Explains it as a colligative effect: solute lowers the chemical potential of the liquid, so ice melts to dilute it",
            "Remembers NaCl gives two particles",
            "Gets about 80 g per kg and comments that real roads need more because of dilution and non-ideal behaviour",
        ],
        "solution": r"$m = 5 / (2 \times 1.86) \approx 1.34$ mol/kg. $1.34 \times 58.5 \approx 78$ g of NaCl per kg of water. In practice, melt dilutes the brine, and salt stops working well below about −10 °C on roads.",
        "followups": [
            "Why is calcium chloride used in very cold places?",
            "Ice-cream makers used salt and ice to freeze cream. How does the same effect make things colder rather than warmer?",
        ],
    },
    {
        "id": "n-resistant-mutants",
        "subject": "natsci",
        "title": "Resistance before the drug",
        "topic": "Evolution and probability",
        "difficulty": 2,
        "prompt": "An infection contains about $10^{10}$ bacteria. A particular mutation that gives antibiotic resistance arises with probability about $10^{-8}$ per cell division. Before any antibiotic is given, roughly how many resistant bacteria are already present? What does this imply for treatment?",
        "hints": [
            "How many cell divisions did it take to build a population of $10^{10}$ from one cell?",
            r"Building $N$ cells from one takes about $N - 1$ divisions. How many of those produce a mutant?",
            "A mutation early in the growth produces a big clone; a late one produces a single cell. How does that affect the numbers?",
        ],
        "insights": [
            "Estimates around 100 new mutation events",
            "Realises the number of resistant cells is larger than that, because early mutants have divided",
            "Concludes resistance is selected, not caused, by the drug; explains combination therapy",
        ],
        "solution": r"About $10^{10}$ divisions $\times 10^{-8} = 100$ independent mutations. Each mutant clone keeps growing, so the total number of resistant cells is several times larger and varies hugely between infections (this is the Luria–Delbrück fluctuation). Resistance already exists before treatment. Using two drugs with independent resistance mechanisms needs both mutations at once, roughly $10^{-16}$ per division, which is very unlikely in a population of $10^{10}$.",
        "followups": [
            "How would you design an experiment to show resistance arises before exposure, not because of it?",
            "Why is it dangerous to stop a course of antibiotics early?",
        ],
    },
    {
        "id": "n-where-fat-goes",
        "subject": "natsci",
        "title": "Where does lost fat go?",
        "topic": "Biochemistry",
        "difficulty": 1,
        "prompt": "When someone loses 10 kg of fat, that mass has to leave the body somehow. Where does it go? Be as quantitative as you can.",
        "hints": [
            "Fat is mostly triglycerides. What elements is it made of?",
            "When fat is broken down completely, what are the products?",
            "Of the carbon, hydrogen and oxygen atoms in fat, which ones end up in carbon dioxide and which in water? How do those leave the body?",
        ],
        "insights": [
            "Writes fat oxidation as fat + O₂ → CO₂ + H₂O",
            "Realises most of the mass leaves as exhaled CO₂, not as energy or sweat",
            "Rough figure: about 84% exhaled, 16% as water",
        ],
        "solution": r"Taking a typical triglyceride as roughly $\text{C}_{55}\text{H}_{104}\text{O}_6$, full oxidation gives $\text{CO}_2$ and $\text{H}_2\text{O}$. Tracking the atoms: all carbon and most oxygen leave as $\text{CO}_2$ through the lungs; the hydrogen leaves as water (urine, sweat, breath). Roughly 8.4 kg of the 10 kg is exhaled. Energy is not mass leaving; $E = mc^2$ effects are negligible.",
        "followups": [
            "So can you lose weight by breathing faster? Why not?",
            "Where does the mass of a tree come from?",
        ],
    },
    {
        "id": "n-ten-degree-rule",
        "subject": "natsci",
        "title": "Double it every ten degrees",
        "topic": "Chemical kinetics",
        "difficulty": 2,
        "prompt": "A common rule of thumb says reaction rates roughly double for every 10 °C rise near room temperature. What activation energy does that correspond to? Is the rule a law?",
        "hints": [
            r"The Arrhenius equation: $k = A e^{-E_a/RT}$.",
            r"Write $k(308)/k(298) = 2$ and take logs.",
            r"$\ln 2 = \frac{E_a}{R}\left(\frac{1}{298} - \frac{1}{308}\right)$.",
        ],
        "insights": [
            "Uses Arrhenius correctly with temperatures in kelvin",
            "Gets about 53 kJ/mol",
            "Explains the rule only holds for that kind of activation energy and that temperature range",
        ],
        "solution": r"$\frac1{298} - \frac1{308} \approx 1.09\times10^{-4}$ K$^{-1}$. $E_a = 8.314 \times 0.693 / 1.09\times10^{-4} \approx 53$ kJ/mol. It's not a law: reactions with larger $E_a$ speed up more, and the doubling interval grows at higher temperatures.",
        "followups": [
            "Why does food last longer in a fridge? Estimate how much longer at 4 °C than at 20 °C.",
            "Enzyme reactions speed up with temperature and then suddenly crash. Why?",
        ],
    },
    {
        "id": "n-green-leaves",
        "subject": "natsci",
        "title": "Why aren't leaves black?",
        "topic": "Biology and physics of light",
        "difficulty": 3,
        "prompt": "Sunlight is brightest around the green part of the spectrum, yet plants reflect green light. Wouldn't a black leaf that absorbs everything be better? Discuss.",
        "hints": [
            "Is the bottleneck in photosynthesis always capturing light? What happens in strong sunlight?",
            "Leaves are stacked in a canopy. What happens to the light that the top leaves don't absorb?",
            "Evolution works with what it has. What pigments did early photosynthesisers use, and what light was left over for them?",
        ],
        "insights": [
            "Notes that in bright sun, light is not the limiting factor; excess absorbed energy causes damage",
            "Mentions that green light penetrates deeper into leaves and canopies, so it isn't completely wasted",
            "Discusses evolutionary history as a plausible but debated explanation, and is comfortable with uncertainty",
        ],
        "solution": "There's no single settled answer, which is the point. Strong arguments: in full sun photosynthesis is limited by other steps (CO₂ fixation), so absorbing more causes photodamage; chlorophyll absorbs red and blue strongly but green weakly, and that weakly absorbed light penetrates deeper into the leaf and canopy where it is used; and the pigments evolved from ancestors whose environment may have shaped them. A good candidate weighs these and admits uncertainty.",
        "followups": [
            "Some plants in deep shade have very dark leaves. Does that fit your argument?",
            "If you were designing life for a planet orbiting a red dwarf star, what colour would its plants be?",
        ],
    },
    {
        "id": "n-liquid-core",
        "subject": "natsci",
        "title": "How do we know the core is liquid?",
        "topic": "Earth science and waves",
        "difficulty": 2,
        "prompt": "Nobody has drilled more than about 12 km into the Earth. So how do we know its outer core is liquid?",
        "hints": [
            "Earthquakes send out waves through the whole planet. What different kinds of seismic waves are there?",
            "P-waves are compressional; S-waves are shear waves. Which of these can travel through a liquid, and why?",
            "If the core blocks one kind of wave, what pattern would seismometers on the far side of the Earth record?",
        ],
        "insights": [
            "Knows S-waves cannot travel through a liquid (a liquid has no shear stiffness)",
            "Describes the S-wave shadow zone beyond about 104° from the quake",
            "Mentions P-wave refraction or the magnetic field as supporting evidence",
        ],
        "solution": "Liquids cannot support shear, so S-waves cannot pass through them. Seismometers more than about 104° from an earthquake receive no direct S-waves, which means a large liquid region in the middle. P-waves are bent at the core boundary, creating their own shadow zone. The geomagnetic field, generated by convecting liquid iron, is supporting evidence. Faint P-wave reflections show the inner core is solid.",
        "followups": [
            "How would you use the size of the shadow zone to estimate the radius of the core?",
            "Why is the inner core solid if it is hotter than the outer core?",
        ],
    },
    {
        "id": "n-dna-length",
        "subject": "natsci",
        "title": "Two metres in a nucleus",
        "topic": "Molecular biology and estimation",
        "difficulty": 1,
        "prompt": "Estimate the total length of DNA in one human cell, then explain how it fits in a nucleus a few micrometres across.",
        "hints": [
            "Roughly how many base pairs are in the human genome? How many copies does a cell carry?",
            r"Adjacent base pairs are about 0.34 nm apart along the helix.",
            "How does DNA wrap and fold? What are histones?",
        ],
        "insights": [
            "Gets about 6 billion base pairs per cell (two copies)",
            "Gets about 2 metres",
            "Explains packaging into nucleosomes, fibres and loops",
        ],
        "solution": r"$3.2\times10^9$ bp per copy $\times 2$ copies $\times 0.34$ nm $\approx 2.2$ m. It wraps around histone proteins (nucleosomes, about 147 bp each), which pack into fibres and loops, compacting the DNA by thousands of times overall, tighter still in mitotic chromosomes.",
        "followups": [
            "If you laid out all the DNA in your body end to end, how far would it go? (About $10^{13}$ cells, so $2\\times10^{13}$ m, roughly 100 times the Earth–Sun distance.)",
            "How does the cell read a gene if the DNA is packed up?",
        ],
    },
    {
        "id": "n-carrier-odds",
        "subject": "natsci",
        "title": "A carrier or not?",
        "topic": "Genetics and conditional probability",
        "difficulty": 2,
        "prompt": "Two parents both carry one copy of a recessive allele for a condition, but neither has the condition. Their child doesn't have it either. What is the probability that the child is a carrier?",
        "hints": [
            "List the four equally likely combinations of alleles the child could inherit.",
            "We know the child doesn't have the condition. Which combinations does that rule out?",
            "Among the remaining equally likely outcomes, how many are carriers?",
        ],
        "insights": [
            "Writes out the Punnett square",
            "Conditions on the information properly: 2/3, not 1/2",
            "Explains why this is a conditional probability",
        ],
        "solution": "Outcomes AA, Aa, aA, aa each 1/4. Unaffected rules out aa, leaving three equally likely: 2 of 3 are carriers, so the probability is 2/3.",
        "followups": [
            "The child grows up and has a child with a non-carrier. What's the probability the grandchild is a carrier? (2/3 × 1/2 = 1/3.)",
            "Why do recessive conditions show up more often in small, isolated populations?",
        ],
    },
]

# Ten harder (difficulty 3) problems per subject, kept in their own file.
from interview_problems_hard import PROBLEMS_HARD  # noqa: E402

PROBLEMS = PROBLEMS + PROBLEMS_HARD

# Ten aeronautical engineering problems, so that branch has real depth.
from interview_problems_aero import PROBLEMS_AERO  # noqa: E402

PROBLEMS = PROBLEMS + PROBLEMS_AERO

_BY_ID = {p["id"]: p for p in PROBLEMS}


def get_problem(pid):
    return _BY_ID.get(pid)


def problems_for(subject, track=None):
    """Problems for a subject; for engineering, optionally one branch.
    "general" (or no track) means every problem in the subject."""
    pool = [p for p in PROBLEMS if p["subject"] == subject]
    if subject == "engineering" and track in ENGINEERING_TRACKS and track != "general":
        pool = [p for p in pool if track in PROBLEM_TRACKS.get(p["id"], ())]
    return pool
