"""
Aeronautical engineering problems: ten more, so the Aeronautical branch has
real depth (it had four). Same fields and conventions as interview_problems.py
(LaTeX in $...$, three escalating hints, insights the tutor listens for, a
tutor-only solution, two follow-ups). All written for Telos; none is copied
from a past paper.

interview_problems.py appends these to PROBLEMS and tags them in
PROBLEM_TRACKS, so problems_for("engineering", "aero") picks them up.
"""

PROBLEMS_AERO = [
    {
        "id": "e-aero-headwind",
        "subject": "engineering",
        "title": "Take off into the wind",
        "topic": "Airspeed and take-off performance",
        "difficulty": 1,
        "prompt": "Pilots always try to take off and land into the wind. Why? A plane needs an airspeed of 75 m/s to take off. Roughly how much runway does a 10 m/s headwind save, and how much extra does a 10 m/s tailwind need?",
        "hints": [
            "What does the wing care about: speed relative to the ground, or relative to the air?",
            r"With a headwind $w$, how fast must the plane be moving over the ground at the moment it lifts off?",
            r"With constant acceleration $a$, the distance to reach ground speed $u$ from rest is $u^2/2a$. Compare the ratios.",
        ],
        "insights": [
            "Separates airspeed (what makes lift) from ground speed (what uses runway)",
            r"Uses $s = u^2/2a$ so the runway scales with the square of ground speed",
            "Gets about 25% shorter into a 10 m/s headwind and about 28% longer with the same tailwind",
        ],
        r"solution": r"Lift depends on airspeed. Into a headwind $w$ the plane only needs ground speed $75 - w$ to be at 75 m/s through the air. Runway $s = u^2/2a$, so the ratio is $\left(\dfrac{65}{75}\right)^2 \approx 0.75$: about 25% less runway. With a tailwind it needs $85$ m/s over the ground: $\left(\dfrac{85}{75}\right)^2 \approx 1.28$, about 28% more. Landing is the same story, and slower ground speed also means less energy for the brakes to absorb.",
        "followups": [
            "Why do aircraft carriers turn into the wind and speed up to launch planes?",
            "Why do birds face into the wind to take off, and why do some run downhill first?",
        ],
    },
    {
        "id": "e-aero-inverted",
        "subject": "engineering",
        "title": "Flying upside down",
        "topic": "Lift and angle of attack",
        "difficulty": 1,
        "prompt": "A common explanation says a wing makes lift because it is curved on top. But aerobatic planes fly upside down for minutes at a time. How is that possible, and what does it tell you about where lift really comes from?",
        "hints": [
            "Does a flat sheet of card held at an angle in a stream of air feel a force? Which way?",
            "What is the angle of attack, and what happens to the lift when you increase it?",
            "Flying inverted, which way must the pilot point the nose, relative to the airflow, to keep the wing pushing towards the sky?",
        ],
        "insights": [
            "Recognises that lift comes mainly from the wing turning the airflow, set by the angle of attack",
            "Explains that the pilot holds the nose up, relative to the sky, so the inverted wing still meets the air at a positive angle",
            "Notes that camber helps but is not essential: aerobatic planes use symmetric wings so they fly the same either way up",
        ],
        "solution": r"Lift comes from the wing deflecting air downwards, and its size is set mainly by the angle of attack (roughly in proportion to it, until the stall). Curvature (camber) gives some lift at zero angle, but a flat or symmetric wing at an angle works too. Upside down, the pilot pitches the nose towards the sky so the inverted wing meets the oncoming air at a positive angle, and it pushes air towards the ground again. A cambered wing needs a larger angle inverted, which costs drag; aerobatic aircraft use symmetric wings, and need fuel and oil systems that work under negative g.",
        "followups": [
            "What happens at the stall, and why does lift drop suddenly instead of gradually?",
            "Paper planes have flat wings. How do they generate lift?",
        ],
    },
    {
        "id": "e-aero-glide-ratio",
        "subject": "engineering",
        "title": "How far can a glider go?",
        "topic": "Lift, drag and gliding flight",
        "difficulty": 2,
        "prompt": "A glider has a lift-to-drag ratio of 50. Released at 1 km in still air, how far can it fly? If it takes on water ballast and becomes heavier, does it go further, less far, or the same distance? And what happens to an airliner that loses all its engines at 10 km?",
        "hints": [
            "Draw the forces on a glider in a steady glide: lift, drag, weight. Nothing else.",
            r"Lift is perpendicular to the flight path and drag along it. Show that the glide angle $\gamma$ satisfies $\tan\gamma = D/L$.",
            "If the weight goes up, can the glider keep the same angle of attack? What has to change to produce the extra lift?",
        ],
        "insights": [
            "Balances forces along and perpendicular to the path and gets the glide slope 1 in L/D",
            "Gets 50 km for the glider and about 170 km for an airliner with L/D around 17",
            r"Explains that a heavier glider flies the same angle faster ($v \propto \sqrt{W}$), so the same distance in less time",
        ],
        r"solution": r"In a steady glide, weight balances lift and drag: $W\cos\gamma = L$ and $W\sin\gamma = D$, so $\tan\gamma = D/L = 1/50$. Distance $= h \times L/D = 1\text{ km}\times50 = 50$ km. An airliner with $L/D \approx 17$ from 10 km can glide about 170 km (real cases, such as the 2001 Air Transat Azores landing, glided over 100 km). Extra weight at the same angle of attack keeps the same $L/D$, so the same glide angle, but needs $\tfrac12\rho v^2SC_L = W$, so $v \propto \sqrt{W}$: same distance, covered faster. Racing pilots carry water ballast for speed and dump it when the lift is weak.",
        "followups": [
            "Why does a headwind reduce the distance over the ground, and should you fly faster or slower into one?",
            r"How do gliders gain height at all? (Thermals, ridge lift and waves.)",
        ],
    },
    {
        "id": "e-aero-pitot",
        "subject": "engineering",
        "title": "What the airspeed indicator really measures",
        "topic": "Bernoulli and air density",
        "difficulty": 2,
        "prompt": "An airliner's airspeed indicator works from a pitot tube, which measures the pressure rise $\\Delta p$ when air is brought to rest. The instrument is calibrated assuming sea-level air. At 11 km it reads 150 m/s. Roughly how fast is the plane really moving through the air? Why do pilots fly by the indicated speed anyway?",
        "hints": [
            r"For air brought to rest from speed $v$, Bernoulli gives $\Delta p = \tfrac12\rho v^2$.",
            r"The instrument computes $v_{\text{ind}} = \sqrt{2\Delta p/\rho_0}$ using sea-level density $\rho_0$. At altitude the air is thinner. What is the true speed?",
            r"Now write the lift as $L = \tfrac12\rho v^2 S C_L$. What combination of $\rho$ and $v$ does the wing care about?",
        ],
        "insights": [
            r"Gets $v_{\text{true}} = v_{\text{ind}}\sqrt{\rho_0/\rho}$",
            "Uses a density at 11 km of about a third of sea level and gets about 270 m/s",
            r"Spots that lift depends on $\tfrac12\rho v^2$, the same quantity the instrument measures, so stall happens at the same indicated speed at any height",
        ],
        r"solution": r"$\Delta p = \tfrac12\rho v_{\text{true}}^2 = \tfrac12\rho_0 v_{\text{ind}}^2$, so $v_{\text{true}} = v_{\text{ind}}\sqrt{\rho_0/\rho}$. With $\rho \approx 0.36$ kg m$^{-3}$ at 11 km and $\rho_0 \approx 1.23$, the factor is about $\sqrt{3.4} \approx 1.8$, so the true airspeed is about 270 m/s. Pilots fly the indicated speed because lift and drag depend on the dynamic pressure $\tfrac12\rho v^2$, which is exactly what the pitot tube measures: the plane stalls at the same indicated speed whatever its altitude. (At these speeds compressibility adds a small correction.)",
        "followups": [
            "Ground speed is different again. What else do you need to know to find it?",
            "A pitot tube blocked by ice once caused a fatal crash. What would the indicator show if the tube's inlet froze shut while the plane climbed?",
        ],
    },
    {
        "id": "e-aero-banked-turn",
        "subject": "engineering",
        "title": "Turning a jumbo jet",
        "topic": "Circular motion and load factor",
        "difficulty": 2,
        "prompt": "An aircraft turns by banking its wings. In a level turn banked at angle $\\varphi$, how much lift must the wings produce compared with straight flight? What happens at $60^\\circ$? Estimate the turning circle of an airliner at 250 m/s banked at $25^\\circ$.",
        "hints": [
            "In a level turn, which force provides the centripetal force, and which force holds the plane up?",
            r"Resolve the lift vertically and horizontally: $L\cos\varphi = mg$ and $L\sin\varphi = mv^2/r$.",
            r"The load factor $n = L/mg$. How does the stall speed depend on $n$, given $L = \tfrac12\rho v^2SC_L$?",
        ],
        "insights": [
            r"Gets $n = 1/\cos\varphi$, so 2g at $60^\circ$",
            r"Shows stall speed rises by $\sqrt n$, about 41% at $60^\circ$",
            r"Gets $r = v^2/(g\tan\varphi)$, about 14 km, and comments on why airliners turn so gently",
        ],
        r"solution": r"Vertically $L\cos\varphi = mg$, horizontally $L\sin\varphi = mv^2/r$. So $n = L/mg = 1/\cos\varphi$: 2 at $60^\circ$, so everyone on board feels twice their weight. Since $C_L$ has a maximum, the stall speed scales as $\sqrt n$: $\sqrt2 \approx 1.41$ times higher at $60^\circ$. Dividing the equations, $\tan\varphi = v^2/rg$, so $r = \dfrac{v^2}{g\tan\varphi} = \dfrac{250^2}{9.8\times0.47} \approx 14$ km, and a full circle takes $2\pi r/v \approx 6$ minutes. Airliners bank gently for comfort and to stay far from the stall.",
        "followups": [
            "Why does a pilot need to pull back on the stick and add power in a steep turn?",
            "A fighter pulls 9g. At what bank angle is that in a level turn, and what does it do to the pilot's blood?",
        ],
    },
    {
        "id": "e-aero-launch-east",
        "subject": "engineering",
        "title": "Why rockets launch east, near the equator",
        "topic": "Orbital mechanics and the rocket equation",
        "difficulty": 2,
        "prompt": "Most orbital launch sites are as close to the equator as a country can manage, and rockets usually head east. Why? Estimate the speed you gain at the equator, and what it saves in fuel for a rocket needing about 9.4 km/s with an exhaust speed of 3 km/s.",
        "hints": [
            "Before launch, is the rocket at rest? Relative to what?",
            r"The Earth turns once in about 86,000 s and has radius $6.4\times10^6$ m. What is the surface speed at the equator, and at latitude $\lambda$?",
            r"The rocket equation: initial mass / final mass $= e^{\Delta v/u}$. Compare the mass ratios with and without the boost.",
        ],
        "insights": [
            "Recognises that the launch site already moves east with the Earth's rotation",
            r"Gets about 465 m/s at the equator, falling as $\cos\lambda$",
            "Uses the rocket equation to turn a 5% saving in delta-v into a mass saving of around 15%",
        ],
        r"solution": r"The ground moves east at $\dfrac{2\pi R}{T} = \dfrac{2\pi\times6.4\times10^6}{86\,164} \approx 465$ m/s at the equator, and $465\cos\lambda$ elsewhere (about 410 m/s at Cape Canaveral, about 320 m/s at Baikonur). Launching east keeps it. Mass ratio $e^{\Delta v/u}$: $e^{9.4/3} \approx 23$ without the boost, $e^{8.94/3} \approx 20$ with it, so the rocket needs about 15% less initial mass for the same payload. Launching west costs twice the benefit, and polar orbits gain nothing from it.",
        "followups": [
            "Israel launches its satellites westward. Why might a country choose to pay that penalty?",
            "Why does the gain matter more in the rocket equation than in a simple sum of speeds?",
        ],
    },
    {
        "id": "e-aero-mach-cone",
        "subject": "engineering",
        "title": "When do you hear the sonic boom?",
        "topic": "Supersonic flow and waves",
        "difficulty": 2,
        "prompt": "A jet flies level at Mach 2 at an altitude of 15 km, passing directly over you. Why is there a boom at all, and roughly how long after it passes overhead do you hear it? Take the speed of sound up there as 295 m/s.",
        "hints": [
            "Think of the sound the plane makes at each moment as an expanding sphere. What happens when the plane outruns its own spheres?",
            r"The spheres pile up on a cone. Show that its half-angle $\mu$ satisfies $\sin\mu = 1/M$.",
            "The boom reaches you when the cone's surface sweeps over you. How far past you is the plane then?",
        ],
        "insights": [
            "Explains the Mach cone as wavefronts piling up into a shock",
            r"Gets $\mu = 30^\circ$ at Mach 2 and the horizontal distance $h/\tan\mu$",
            "Gets about 26 km and 44 s, and notes that the boom is heard along the whole path, not once",
        ],
        r"solution": r"Supersonic, the plane outruns its own sound: the wavefronts emitted along its path pile up on a cone with $\sin\mu = 1/M$, so $\mu = 30^\circ$ at Mach 2. The cone trails the plane. You hear the boom when the cone surface reaches you, by which time the plane is a horizontal distance $x = h/\tan\mu = 15/0.577 \approx 26$ km past. At $2\times295 = 590$ m/s that takes about 44 s. The boom is not a one-off when 'breaking the sound barrier': the cone sweeps a carpet along the whole flight path. (Real sound speed varies with height, which bends the rays.)",
        "followups": [
            "Why was Concorde only allowed to fly supersonic over the sea?",
            "Why do you often hear a double bang?",
        ],
    },
    {
        "id": "e-aero-min-drag",
        "subject": "engineering",
        "title": "The speed with the least drag",
        "topic": "Drag polar and optimisation",
        "difficulty": 3,
        "prompt": "An aircraft in level flight has two kinds of drag: parasite drag, which grows like $v^2$, and lift-induced drag, which falls like $1/v^2$. Write $D = av^2 + b/v^2$. At what speed is the drag smallest? A jet engine burns fuel in proportion to thrust; at what speed does a jet use the least fuel per kilometre?",
        "hints": [
            "Why should induced drag fall as the plane goes faster? Think about the angle of attack needed to support the same weight.",
            r"Minimise $D(v)$ by differentiating. What can you say about the two terms at the minimum?",
            r"Fuel per kilometre is fuel per second divided by speed. For a jet that is proportional to $D/v$. Minimise that instead.",
        ],
        "insights": [
            "Explains why induced drag falls with speed: faster flight needs less angle of attack, so less downwash",
            r"Finds $v^4 = b/a$, where the two drags are equal",
            r"Finds that a jet should fly faster, at $3^{1/4} \approx 1.32$ times the minimum-drag speed, where parasite drag is three times the induced drag",
        ],
        r"solution": r"Faster flight needs a smaller lift coefficient for the same weight, so less downwash and less induced drag, $\propto 1/v^2$. $D'(v) = 2av - 2b/v^3 = 0$ gives $v_{md}^4 = b/a$, and there $av^2 = b/v^2$: the two drags are equal. For a jet, fuel per second $\propto$ thrust $= D$, so fuel per km $\propto D/v = av + b/v^3$. Setting the derivative $a - 3b/v^4$ to zero gives $v^4 = 3b/a$, so $v = 3^{1/4}v_{md} \approx 1.32\,v_{md}$, where parasite drag is three times the induced. A propeller aircraft, whose fuel scales with power $Dv$, has its best range at $v_{md}$ itself.",
        "followups": [
            "Which speed would you choose to stay airborne as long as possible (endurance) in a propeller plane, if fuel scales with power?",
            "Why does an airliner climb higher as it burns fuel and gets lighter?",
        ],
    },
    {
        "id": "e-aero-hover-power",
        "subject": "engineering",
        "title": "The power to hover",
        "topic": "Momentum theory and rotors",
        "difficulty": 3,
        "prompt": "Estimate the power a 2-tonne helicopter with a 6 m rotor radius needs just to hover. Why are helicopter rotors so large, and why do helicopters struggle on hot days at high altitude?",
        "hints": [
            r"The rotor pushes air down. If air passes through the disc (area $A$) at speed $v_i$, what mass flows through per second?",
            r"Momentum theory says the air ends up moving at $2v_i$ far below. Thrust = rate of change of momentum: $T = (\rho A v_i)(2v_i)$.",
            r"The ideal power is $P = Tv_i$. Eliminate $v_i$ to get $P$ in terms of $T$, $\rho$ and $A$.",
        ],
        "insights": [
            "Models the rotor as an actuator disc giving momentum to a stream of air",
            r"Derives $P = \sqrt{T^3/(2\rho A)}$ and gets roughly 170 kW ideal, more like 250 kW real",
            "Explains that a bigger disc (or denser air) gives the same thrust from slower air, which needs less power",
        ],
        r"solution": r"Mass flow $\rho Av_i$, final speed $2v_i$, so $T = 2\rho Av_i^2$, giving $v_i = \sqrt{T/2\rho A}$ and $P = Tv_i = \sqrt{\dfrac{T^3}{2\rho A}}$. With $T = 2000\times9.8 \approx 1.96\times10^4$ N, $A = \pi\times6^2 \approx 113$ m², $\rho = 1.2$: $v_i \approx 8.5$ m/s and $P \approx 1.7\times10^5$ W. Real rotors lose about 30–40% more to blade drag, so about 250 kW. Since $P \propto 1/\sqrt{A}$, pushing a lot of air gently beats pushing a little air hard, hence the large rotors. Hot, high air is less dense, so the power needed rises and the engine also produces less.",
        "followups": [
            "Why does a helicopter need less power in forward flight than in a hover?",
            "A drone weighs 1 kg and has four 10 cm-radius propellers. Estimate its hover power, and its flight time on a 50 Wh battery.",
        ],
    },
    {
        "id": "e-aero-span",
        "subject": "engineering",
        "title": "Why gliders have long, thin wings",
        "topic": "Induced drag and wing design",
        "difficulty": 3,
        "prompt": "A wing of span $b$ in an airstream of speed $v$ affects roughly a tube of air of diameter $b$. Use that idea to estimate the induced drag of a wing producing lift $L$. Why do gliders and long-range airliners have such long, thin wings?",
        "hints": [
            r"What mass of air per second passes through a circle of diameter $b$ at speed $v$?",
            r"To make lift $L$, the wing gives that air a downward velocity $w$, so $L = \dot m w$. What kinetic energy does the air carry away each second?",
            r"That energy per second is the induced power; divide by $v$ for the induced drag. Which wing dimension does it depend on?",
        ],
        "insights": [
            r"Estimates $\dot m \approx \rho v\pi b^2/4$ and the downwash $w = L/\dot m$",
            r"Gets $D_i \sim \dfrac{L^2}{\tfrac12\rho v^2\,\pi b^2}$, depending on the span, not the wing area",
            "Applies it: long spans cut induced drag, which matters most for slow or long-range flight",
        ],
        r"solution": r"$\dot m \approx \rho v\pi b^2/4$; lift needs $w = L/\dot m$. The energy carried off per second is $\tfrac12\dot m w^2 = \dfrac{L^2}{2\dot m}$, so $D_i = \dfrac{L^2}{2\dot m v} = \dfrac{2L^2}{\rho v^2\pi b^2} = \dfrac{L^2}{\tfrac12\rho v^2\,\pi b^2}$, which matches the exact result for the best (elliptical) wing. It depends on span squared, not area. Airliner check: $L = 4\times10^6$ N, $\tfrac12\rho v^2 \approx 11\,000$ Pa at cruise, $b = 65$ m gives $D_i \approx 10^5$ N, roughly half the total drag. Gliders fly slowly, where induced drag dominates, so they have spans of 18 m or more on narrow wings; the limit is the weight and strength needed to stop long wings bending.",
        "followups": [
            "What are winglets for, and why are they a compromise rather than a free lunch?",
            "Why do geese fly in a V formation?",
        ],
    },
]
