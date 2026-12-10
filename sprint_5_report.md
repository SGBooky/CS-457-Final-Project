Sprint 5 Report

**Student:** Ben Schlicting
**Course:** CS-457 Computer Networks and the Internet  
**Date:** December 9, 2026

## 1. Architectural Model Selection (Threads vs. Selectors):

The choice that was made was threading. The reason this was choosen was mainly because of how the game works which is a battle trivia game. In it you have two players choose options from A to D in a 15 second time frame. This means that you have one worker per client node. Also additional timer threads for the 15s answer window and 60s reconnect grace. We did not use select/selectors as a single event loop would add complexity without being needed for our simple game. It would probably be a better choice if our game had more compliexity.

The trade-offs

## 1. Architectural Model Selection (Threads vs. Selectors):
